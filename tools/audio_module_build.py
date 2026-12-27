"""What a build of the audio core (``native/audio``, ``_srpss_audio_core``) has to be, on the runner and after the
download: the part of the remote build contract that differs from the graphics core's. It has no Qt and no shaders; what
counts is what the file depends on, its ABI and that it passed its own check.

``tools/github_remote_build.py`` owns everything else (its targets ``audio_module`` and ``audio_module_linux``,
dispatch, download, hashes, publication into ``release/``) and calls this module for those two. Each builds three modules
from the same sources: the audio core, the test player's own (``tools/smp_player.py``), in which a press on Play opens a
device, and the one the products carry (``core/audio/app_sounds.py``), in which the app plays its own short sounds.

    python tools/audio_module_build.py stage --target audio_module --build-dir DIR      (the workflow's own step)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Mapping

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rendering.native.elf_check import read_elf  # noqa: E402
from rendering.native.runtime_check import read_imports  # noqa: E402
from tools.linux_native_inventory import glibc_problems  # noqa: E402

SOURCE = "native/audio"
MODULE_NAME = "_srpss_audio_core"
#: The modules beside it, by the report of each one's own check: its name and its folder beside the core's.
BESIDE = {"listener": ("_srpss_audio_listener", "audio_listener"), "app": ("_srpss_app_sound", "app_sound")}
MODULES = {"check": MODULE_NAME, **{report: name for report, (name, _) in BESIDE.items()}}
#: Licence texts of the code compiled in, copied from the sources by the build and carried beside the module.
LICENCES_DIR = "licences"

#: Everything the module may ask of the system it is loaded on. Anything else (a C++ runtime of its own version, Qt, a
#: codec library someone would have to install) is refused, so the lists grow only with a reason. The "api-ms" name is
#: Windows itself, from version 8 on: the call a thread sleeps in until another one rings (std::atomic's wait). ole32 is
#: how Windows' sound devices are reached, avrt how it is told that the thread that feeds one must not be late, advapi32
#: how it says whether its sound service runs. Linux' libpulse is not listed: it is opened when it is first needed, and
#: the module loads without it.
WINDOWS_DLLS = frozenset({"python3.dll", "kernel32.dll", "api-ms-win-core-synch-l1-2-0.dll", "ole32.dll", "avrt.dll",
                          "advapi32.dll"})
LINUX_LIBRARIES = frozenset({"libstdc++.so.6", "libgcc_s.so.1", "libm.so.6", "libc.so.6", "ld-linux-x86-64.so.2"})
GLIBC_FLOOR = (2, 35)

_ABI = re.compile(r"^#define SRPSS_AUDIO_CORE_ABI (\d+)$", re.MULTILINE)
_SABI = re.compile(r"\bUSE_SABI (\d+)\.(\d+)\b")


class AudioModuleError(ValueError):
    """The file or its evidence is not an audio core this commit can accept."""


def contract(read: Callable[[str], str]) -> dict[str, int]:
    """The ABI and the Python API of a commit's sources; ``read`` returns a repository file's text."""
    abi, api = _ABI.search(read(f"{SOURCE}/src/abi.h")), _SABI.search(read(f"{SOURCE}/CMakeLists.txt"))
    if abi is None or api is None:
        raise AudioModuleError("the commit's audio core names no ABI or no stable Python API")
    return {"native_abi": int(abi[1]), "py_limited_api": (int(api[1]) << 24) | (int(api[2]) << 16)}


def file_problems(path: Path, platform: str) -> list[str]:
    """What the module file asks of a system beyond what it may (empty when nothing). Read from the file, never run."""
    try:
        if platform == "windows-x86_64":
            return [f"it needs {name}" for name in sorted(set(read_imports(path)) - WINDOWS_DLLS)]
        facts = read_elf(path)
    except ValueError as exc:                            # both readers' own errors are ValueErrors
        return [f"it is no {platform} library: {exc}"]
    problems = [f"it needs {name}" for name in sorted(set(facts.needed) - LINUX_LIBRARIES)]
    if facts.rpath is not None or facts.runpath is not None:
        problems.append("it carries a library search path of the build machine")
    return problems + glibc_problems(facts, GLIBC_FLOOR)


def folders(payload: str) -> tuple[str, ...]:
    """Where the modules go: the core's folder, and those of the others beside it."""
    return (payload, *(str(PurePosixPath(payload).with_name(folder)) for _, folder in BESIDE.values()))


def modules(target: Any) -> dict[str, str]:
    """What a target publishes, below ``release/``: the report of each module's own check, and its file."""
    file = PurePosixPath(target.primary).name
    return {report: f"{folder}/{file.replace(MODULE_NAME, name)}"
            for (report, name), folder in zip(MODULES.items(), folders(str(PurePosixPath(target.primary).parent)))}


def stage(root: Path, build_dir: Path, target: Any) -> list[Path]:
    """(Runner) The compiled modules, each with the licence texts, placed where the target publishes them."""
    placed = []
    for name in modules(target).values():
        module, payload = build_dir / Path(name).name, (root / "release" / name).parent
        if not module.is_file():
            raise AudioModuleError(f"the build produced no {module.name} in {build_dir}")
        shutil.rmtree(payload, ignore_errors=True)
        payload.mkdir(parents=True)
        placed.append(Path(shutil.copy2(module, payload / module.name)))
        if (build_dir / LICENCES_DIR).is_dir():
            shutil.copytree(build_dir / LICENCES_DIR, payload / LICENCES_DIR)
            placed += [path for path in (payload / LICENCES_DIR).rglob("*") if path.is_file()]
    return placed


#: What the runner writes besides the compiler's log, and what in each must be true of every entry. The check of the module
#: itself (``native/audio/check.py``) and of the two beside it, the core's own tests (``srpss_audio_tests``), FFmpeg's
#: verdict on files of many encoders (``native/audio/judge.py``), on Windows what the system says about its sound devices
#: (``srpss_audio_listing``), and on Linux the player on a sound server that leads nowhere (``srpss_audio_null_sink``),
#: the tests once more under a memory checker, and the proof that they can fail (``native/audio/controls.py``).
REPORTS = {**{report: ("checks", None) for report in MODULES}, "tests": ("tests", "ok"), "judge": ("files", "agrees"),
           "listing": ("tests", "ok"), "null_sink": ("tests", "ok"),
           "tests_checked": ("tests", "ok"), "controls": ("controls", "caught")}
#: Of each module's own check: what it must have said. The last one is asked on GitHub's own machines only.
SAYS = {report: ("it has no other module's way to a device", *(("it opens nothing before it is told to",) if report in BESIDE else ()))
        for report in MODULES}


def _report(root: Path, target: Any, token: str, kind: str) -> dict[str, Any]:
    """One of the runner's reports, refused unless everything in it passed."""
    from tools.github_remote_build import REPORTS_DIR

    name, (part, field) = f"{target.key}_{kind}_{token}.json", REPORTS[kind]
    try:
        report = json.loads((root / REPORTS_DIR / name).read_text(encoding="utf-8"))
        failed = [key for key, value in report[part].items() if (value if field is None else value[field]) is not True]
        passed = report["ok"] is True and bool(report[part]) and not failed
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise AudioModuleError(f"no usable report {name}: {exc!r}") from exc
    if not passed:
        raise AudioModuleError(f"the runner's {kind} did not pass: {failed or 'nothing was run'}")
    return report


def report_names(key: str, platform: str) -> tuple[str, ...]:
    """The target's reports for its table entry, ``{token}`` still to be filled."""
    others = {"listing"} if platform.startswith("linux") else {"null_sink", "tests_checked", "controls"}
    kinds = [kind for kind in REPORTS if kind not in others]
    return tuple(f"{key}_{kind}_{{token}}.json" for kind in kinds)


def manifest_fields(root: Path, target: Any, token: str) -> dict[str, Any]:
    """What the manifest records of the module beyond its files' hashes."""
    info = _report(root, target, token, "check").get("runtime_info")
    if not isinstance(info, dict):
        raise AudioModuleError("the check does not say which module it was")
    return {"native_source": target.source, "platform": info.get("platform"), "architecture": info.get("architecture"),
            "module_name": info.get("module"), "native_abi": info.get("abi"),
            "py_limited_api": info.get("py_limited_api"), "compiler": info.get("compiler")}


def validate(root: Path, manifest: Mapping[str, Any], target: Any, token: str, expected: Mapping[str, int], *,
             run_id: str | None, run_attempt: str | None) -> None:
    """Refuse a build that is not this commit's audio core, whole and checked. ``root`` holds the
    release and the report folder as the runner made them; the files' own hashes are the caller's check. ``expected`` is the built commit's
    ``contract``, the run's identity comes from GitHub."""
    from tools.github_remote_build import REPORTS_PREFIX

    if not run_id or not run_attempt:
        raise AudioModuleError("the run that built the module is not known")
    wanted = {"native_source": SOURCE, "platform": target.platform.split("-")[0], "architecture": "x86_64",
              "module_name": target.module_name, **expected,
              "github_run_id": run_id, "github_run_attempt": run_attempt}
    recorded = {**manifest_fields(root, target, token), **wanted}
    for name, value in recorded.items():
        if manifest.get(name) != value:
            raise AudioModuleError(f"manifest {name} is {manifest.get(name)!r}, expected {value!r}")
    for name in target.reports:
        if REPORTS_PREFIX + name.format(token=token) not in manifest["files"]:
            raise AudioModuleError(f"the manifest does not cover {name.format(token=token)}")
    for kind in REPORTS:
        if f"{target.key}_{kind}_{{token}}.json" in target.reports:
            _report(root, target, token, kind)
    for kind, file in modules(target).items():
        report, module = _report(root, target, token, kind), root / "release" / file
        info = report.get("runtime_info")
        if not module.is_file() or report.get("module_sha256") != hashlib.sha256(module.read_bytes()).hexdigest():
            raise AudioModuleError(f"the runner checked another file than the {module.name} it published")
        if not isinstance(info, dict) or (info.get("module"), info.get("abi")) != (MODULES[kind], expected["native_abi"]):
            raise AudioModuleError(f"{module.name} is not the module of this commit")
        for said in SAYS[kind]:
            if said not in report["checks"]:
                raise AudioModuleError(f"nobody has checked of {module.name}: {said}")
        problems = file_problems(module, target.platform)
        if problems:
            raise AudioModuleError(f"{module.name} asks for more than a system has to have: {'; '.join(problems)}")


def main(argv: list[str] | None = None) -> int:
    from tools.github_remote_build import AUDIO_TARGETS

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("stage",))
    parser.add_argument("--target", choices=sorted(AUDIO_TARGETS), required=True)
    parser.add_argument("--build-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    target = AUDIO_TARGETS[args.target]
    try:
        placed = stage(ROOT, args.build_dir.resolve(), target)
    except AudioModuleError as exc:
        print(f"[AUDIO-BUILD] {exc}", file=sys.stderr)
        return 1
    print(f"[AUDIO-BUILD] Staged {len(placed)} files into release/{' and release/'.join(target.payload_dirs)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
