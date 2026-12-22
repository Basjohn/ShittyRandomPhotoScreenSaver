"""Compile the audio core on GitHub's runner, Windows or Linux: the one CMake call, made by
``.github/workflows/audio-module.yml``. It downloads nothing; ninja is the Python package ``requirements.txt`` pins.

    python native/audio/build.py --build-dir DIR
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parent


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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--build-dir", type=Path, required=True)
    args = parser.parse_args()
    import ninja

    program = Path(ninja.BIN_DIR) / ("ninja.exe" if os.name == "nt" else "ninja")
    environment = msvc_environment() if os.name == "nt" else dict(os.environ)
    build = args.build_dir.resolve()
    for command in (
        ["cmake", "-S", str(SOURCE), "-B", str(build), "-G", "Ninja", f"-DCMAKE_MAKE_PROGRAM={program}",
         "-DCMAKE_BUILD_TYPE=Release", f"-DPython_EXECUTABLE={sys.executable}"],
        ["cmake", "--build", str(build)],
    ):
        print(subprocess.list2cmdline(command), flush=True)
        # The compiler is found on the new environment's PATH, which is not this process's: ask for it by full name.
        found = _which(command[0], environment)
        if subprocess.run([found, *command[1:]], env=environment).returncode:
            return 1
    return 0


def _which(name: str, environment: dict[str, str]) -> str:
    import shutil

    path = next((value for key, value in environment.items() if key.upper() == "PATH"), "")
    found = shutil.which(name, path=path)
    if not found:
        raise SystemExit(f"{name} is not on the runner's PATH")
    return found


if __name__ == "__main__":
    raise SystemExit(main())
