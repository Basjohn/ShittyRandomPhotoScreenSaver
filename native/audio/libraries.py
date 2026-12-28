"""The code of others the audio core is built from, on GitHub's runner only (called by ``build.py``).

``libraries.json`` is its one list: each library is a pinned release with its sha256, or a commit where a project makes no
releases. ``ships`` says whether it goes into the module or only into the tests. Every download is checked before
anything is unpacked, and a shipping library whose licence text is not the one that was read and pinned is refused.
``only_licence``: nothing of it is compiled in, but something in our own code comes from it. ``program``: an encoder of its that
makes files for the judge, on Linux, where the judge has its other programs too.

The result is one folder with ``include/``, ``lib/`` (static libraries), ``src/<name>/`` (the sources), ``bin/`` (the programs)
and ``licences/<name>.txt`` for what ships.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tarfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

TABLE = Path(__file__).with_name("libraries.json")
SPARED = Path(__file__).resolve().parent / "tests" / "search" / "spared.txt"  # what the search does not complain of
STAMP = "libraries_done.json"
WITH_PROGRAMS = " with programs"  # stands behind the stamp
#: Every library is built with these. The runtime is the module's own; no symbol of theirs is visible outside it.
OPTIONS = (
    "CMAKE_BUILD_TYPE=Release", "BUILD_SHARED_LIBS=OFF", "BUILD_TESTING=OFF", "CMAKE_POSITION_INDEPENDENT_CODE=ON",
    "CMAKE_C_VISIBILITY_PRESET=hidden", "CMAKE_INSTALL_LIBDIR=lib", "CMAKE_POLICY_VERSION_MINIMUM=3.5",
    "CMAKE_POLICY_DEFAULT_CMP0091=NEW", "CMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded",
)

#: What a damaged file makes a decoder add and multiply runs over the end of a number, and the libraries let it: the sound is
#: wrong and nothing else. C leaves that undefined, so the compiler is told that such a number begins again from the other
#: end. Microsoft's documents no such switch.
C_FLAGS = "" if os.name == "nt" else "-fwrapv"
_CHECKED = " -fsanitize=address -fno-omit-frame-pointer"
_SEARCHED = (" -fsanitize=fuzzer-no-link,address,undefined -fno-sanitize=signed-integer-overflow,shift-base"
             f" -fsanitize-ignorelist={SPARED.as_posix()}"
             " -fno-sanitize-recover=undefined -fno-omit-frame-pointer -gline-tables-only")

Run = Callable[[list[str]], None]


def table() -> dict[str, dict]:
    return json.loads(TABLE.read_text(encoding="utf-8"))


def _fetch(name: str, pin: dict, folder: Path) -> Path:
    """The library's sources below ``folder``, unpacked only when they are exactly what is pinned."""
    target = folder / name
    if "git" in pin:
        target.mkdir(parents=True)
        for command in (["init", "--quiet"], ["fetch", "--quiet", "--depth", "1", pin["git"], pin["commit"]],
                        ["-c", "core.autocrlf=false", "checkout", "--quiet", "FETCH_HEAD"]):
            subprocess.run(["git", "-C", str(target), *command], check=True)
        got = subprocess.run(["git", "-C", str(target), "rev-parse", "HEAD"], check=True, capture_output=True,
                             text=True).stdout.strip()
        if got != pin["commit"]:
            raise ValueError(f"commit {got}, pinned {pin['commit']}")
        return target
    request = urllib.request.Request(pin["url"], headers={"User-Agent": "audio-core-build/1"})
    with urllib.request.urlopen(request, timeout=120) as response:
        data = response.read()
    got = hashlib.sha256(data).hexdigest()
    if got != pin["sha256"]:
        raise ValueError(f"sha256 {got} of {len(data)} bytes, pinned {pin['sha256']}")
    archive = folder / pin["url"].rsplit("/", 1)[1]
    archive.write_bytes(data)
    unpacked = folder / f"{name}_unpacked"
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(unpacked)
    else:
        with tarfile.open(archive) as bundle:
            bundle.extractall(unpacked, filter="data")
    inside = list(unpacked.iterdir())  # one folder with everything in it, or everything at once
    (inside[0] if len(inside) == 1 else unpacked).rename(target)
    return target


def _licence(name: str, pin: dict, source: Path, prefix: Path) -> None:
    names = pin["licence"] if isinstance(pin["licence"], list) else [pin["licence"]]
    text = b"".join((source / one).read_bytes() for one in names).replace(b"\r\n", b"\n")
    if not pin["ships"]:
        return
    got = hashlib.sha256(text).hexdigest()
    if got != pin["licence_sha256"]:
        raise ValueError(f"its licence text is another one than was read ({got}):\n{text.decode('utf-8', 'replace')}")
    (prefix / "licences").mkdir(exist_ok=True)
    head = f"{name} {pin['version']}\n{pin.get('url', pin.get('git'))}\n\n"
    (prefix / "licences" / f"{name}.txt").write_bytes(head.encode("utf-8") + text)


def prepare(prefix: Path, work: Path, run: Run, generator: list[str], *, memory_checked: bool = False,
            searched: bool = False, programs: bool = True) -> list[str]:
    """Fill ``prefix``. Gives what went wrong, library by library, so that one build shows every problem; a prefix that
    is already whole is left alone. ``run`` runs a command in the compiler's environment and raises when it fails.
    ``programs``: with the judge's encoders. A prefix that has them does for those who need none, but not the other way."""
    options = [f"-D{option}" for option in OPTIONS]
    if C_FLAGS:
        options.append(f"-DCMAKE_C_FLAGS={C_FLAGS}{_SEARCHED if searched else _CHECKED if memory_checked else ''}")
    stamp = hashlib.sha256(TABLE.read_bytes() + Path(__file__).read_bytes() + repr(options).encode()
                           + (SPARED.read_bytes() if searched else b"")).hexdigest()
    programs = programs and os.name != "nt" and not memory_checked and not searched
    done = (prefix / STAMP).read_text(encoding="utf-8") if (prefix / STAMP).is_file() else ""
    if done == stamp + WITH_PROGRAMS or (done == stamp and not programs):
        print(f"[LIBRARIES] {prefix} is whole", flush=True)
        return []
    for folder in (prefix, work):
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
    problems = []
    for name, pin in table().items():
        try:
            source = _fetch(name, pin, work)
            _licence(name, pin, source, prefix)
            if "program" in pin and programs:
                build = work / f"{name}_build"
                run(["cmake", "-S", str(source), "-B", str(build), *generator, "-DCMAKE_BUILD_TYPE=Release",
                     "-DCMAKE_POLICY_VERSION_MINIMUM=3.5"])
                run(["cmake", "--build", str(build), "--target", pin["program"]])
                (prefix / "bin").mkdir(exist_ok=True)
                shutil.copy2(build / pin["program"], prefix / "bin")
            if pin.get("only_licence"):
                continue
            if "cmake" in pin:
                build = work / f"{name}_build"
                run(["cmake", "-S", str(source / pin.get("folder", ".")), "-B", str(build), *generator, *options,
                     f"-DCMAKE_INSTALL_PREFIX={prefix}", f"-DCMAKE_PREFIX_PATH={prefix}",
                     *(f"-D{option}" for option in pin["cmake"])])
                run(["cmake", "--build", str(build), "--target", "install"])
            shutil.copytree(source, prefix / "src" / name, ignore=shutil.ignore_patterns(".git", "*.wav", "*.mp3"))
            print(f"[LIBRARIES] {name} {pin['version']} is ready", flush=True)
        except (OSError, ValueError, subprocess.CalledProcessError, tarfile.TarError, zipfile.BadZipFile) as exc:
            problems.append(f"{name}: {exc}")
            print(f"[LIBRARIES] {name} FAILED: {exc}", flush=True)
    if not problems:
        (prefix / STAMP).write_text(stamp + (WITH_PROGRAMS if programs else ""), encoding="utf-8")
    return problems
