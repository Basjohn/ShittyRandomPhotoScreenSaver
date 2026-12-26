"""Compile the audio core and its tests on GitHub's runner, Windows or Linux (``.github/workflows/audio-module.yml``):
first the libraries of ``libraries.json``, then ours. ninja is the Python package ``requirements.txt`` pins.

    python native/audio/build.py --build-dir DIR --libraries DIR
    python native/audio/build.py --build-dir DIR --libraries DIR --memory-checked      (Linux: tests only, stopping at the
                                                                                        first bad memory access)
    python native/audio/build.py --build-dir DIR --libraries DIR --searched            (Linux, clang: the search that learns)
    python native/audio/build.py --build-dir DIR --libraries DIR --define SWITCH=ON --only PROGRAM   (one program that is
                                                                                        not part of the usual build)
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
if str(SOURCE) not in sys.path:
    sys.path.insert(0, str(SOURCE))

import libraries  # noqa: E402


def msvc_environment() -> dict[str, str]:
    """The environment of the newest Visual Studio's x64 compiler. Any toolset will do: the module carries its own
    runtime, so it does not depend on the one of the Python that loads it."""
    vswhere = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    root = subprocess.run(
        [str(vswhere), "-latest", "-products", "*", "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
         "-property", "installationPath"], check=True, capture_output=True, text=True).stdout.strip()
    if not root:
        raise SystemExit("no Visual Studio with the x64 C++ tools was found")
    script = Path(root) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
    # cmd's own quoting: the whole command in one pair of quotes, the script in another.
    listed = subprocess.run(f'cmd /d /s /c ""{script}" >nul && set"', check=True, capture_output=True, text=True).stdout
    environment = dict(line.split("=", 1) for line in listed.splitlines() if "=" in line and not line.startswith("="))
    print(f"MSVC {environment.get('VCToolsVersion', 'unknown')} from {root}", flush=True)
    return environment


class Tools:
    """The compiler's environment, and CMake with ninja in it."""

    def __init__(self) -> None:
        import ninja

        program = Path(ninja.BIN_DIR) / ("ninja.exe" if os.name == "nt" else "ninja")
        self.environment = msvc_environment() if os.name == "nt" else dict(os.environ)
        self.generator = ["-G", "Ninja", f"-DCMAKE_MAKE_PROGRAM={program}"]

    def run(self, command: list[str]) -> None:
        print(subprocess.list2cmdline(command), flush=True)
        # The program is found on the new environment's PATH, which is not this process's: ask for it by full name.
        path = next((value for key, value in self.environment.items() if key.upper() == "PATH"), "")
        found = shutil.which(command[0], path=path)
        if not found:
            raise SystemExit(f"{command[0]} is not on the runner's PATH")
        subprocess.run([found, *command[1:]], env=self.environment, check=True)

    def configure(self, source: Path, build: Path, prefix: Path, *, memory_checked: bool = False, searched: bool = False,
                  define: tuple[str, ...] = ()) -> None:
        self.run(["cmake", "-S", str(source), "-B", str(build), *self.generator, "-DCMAKE_BUILD_TYPE=Release",
                  f"-DPython_EXECUTABLE={sys.executable}", f"-DSRPSS_AUDIO_LIBRARIES={prefix}",
                  f"-DSRPSS_AUDIO_MEMORY_CHECKED={'ON' if memory_checked else 'OFF'}",
                  f"-DSRPSS_AUDIO_SEARCH={'ON' if searched else 'OFF'}",
                  *(f"-D{one}" for one in define)])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--build-dir", type=Path, required=True)
    parser.add_argument("--libraries", type=Path, required=True, help="where the built libraries are or go")
    parser.add_argument("--memory-checked", action="store_true")
    parser.add_argument("--searched", action="store_true", help="the search that learns, memory-checked, by clang (search.py)")
    parser.add_argument("--define", action="append", default=[], metavar="SWITCH=ON")
    parser.add_argument("--only", default="all", metavar="PROGRAM")
    args = parser.parse_args()
    build, prefix = args.build_dir.resolve(), args.libraries.resolve()
    tools = Tools()
    if args.searched:
        tools.environment = {"CC": "clang", "CXX": "clang++", **tools.environment}
    problems = libraries.prepare(prefix, prefix.with_name(prefix.name + "_work"), tools.run, tools.generator,
                                 memory_checked=args.memory_checked, searched=args.searched)
    try:
        tools.configure(SOURCE, build, prefix, memory_checked=args.memory_checked or args.searched, searched=args.searched,
                        define=tuple(args.define))
        # -k 0: one build shows every error
        tools.run(["cmake", "--build", str(build), "--target", args.only, "--", "-k", "0"])
    except subprocess.CalledProcessError as exc:
        problems.append(f"ours: {exc}")
    if (prefix / "licences").is_dir():
        shutil.copytree(prefix / "licences", build / "licences", dirs_exist_ok=True)
    for problem in problems:
        print(f"[AUDIO-BUILD] {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
