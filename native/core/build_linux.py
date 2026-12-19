"""Configure and build the Linux native core using the explicit SDK and PySide venv.

The authorized build runner invokes this entry; this script performs no downloads or environment setup.
"""
from __future__ import annotations

import argparse
import os
import platform
import subprocess
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parent


def _file(path: Path, label: str, *, executable: bool = False) -> Path:
    if not path.is_file() or (executable and not os.access(path, os.X_OK)):
        raise ValueError(f'{label} missing or not usable: {path}')
    return path


def build(build_dir: Path, venv: Path, sdk_root: Path) -> None:
    if sys.platform != 'linux' or platform.machine().lower() not in ('x86_64', 'amd64'):
        raise ValueError('Linux x86_64 is required')
    build_dir, venv, sdk_root = (Path(p).resolve() for p in (build_dir, venv, sdk_root))
    python = _file(venv / 'bin/python', 'venv Python', executable=True)
    ninja = _file(sdk_root / 'venv/bin/ninja', 'SDK tool-venv ninja', executable=True)
    qt = sdk_root / 'qt'
    _file(qt / 'lib/cmake/Qt6/Qt6Config.cmake', 'Qt SDK CMake package')
    for name in ('Core', 'Gui', 'Qml', 'Quick'):
        for suffix in ('', 'Private'):
            package = f'Qt6{name}{suffix}'
            _file(qt / 'lib/cmake' / package / f'{package}Config.cmake', f'{package} CMake package')
    vulkan = sdk_root / 'vulkan_headers/include'
    _file(vulkan / 'vulkan/vulkan.h', 'Vulkan headers')
    if build_dir.exists() and not build_dir.is_dir():
        raise ValueError(f'build directory is not a directory: {build_dir}')
    # Resolve using the requested interpreter; importing the package does not construct a Qt application.
    probe = subprocess.run([str(python), '-c',
                            'import pathlib, PySide6; print(pathlib.Path(PySide6.__file__).resolve().parent / "qsb")'],
                           check=True, capture_output=True, text=True)
    qsb = Path(probe.stdout.strip()).resolve()
    if not qsb.is_relative_to(venv):
        raise ValueError(f'PySide qsb is outside requested venv: {qsb}')
    _file(qsb, 'PySide qsb', executable=True)
    subprocess.run(['cmake', '-S', str(SOURCE), '-B', str(build_dir), '-G', 'Ninja',
                    f'-DCMAKE_MAKE_PROGRAM={ninja}', '-DCMAKE_BUILD_TYPE=Release',
                    f'-DCMAKE_PREFIX_PATH={qt}', f'-DPython_EXECUTABLE={python}',
                    f'-DCORE_QSB={qsb}', f'-DCORE_VULKAN_INCLUDE={vulkan}',
                    f'-DCORE_UPSCALERS={sdk_root / "upscalers"}',
                    # PySide QtGui binds libGL; avoid adding an unmapped libOpenGL provider via SDK interfaces.
                    '-DOpenGL_GL_PREFERENCE=LEGACY',
                    '-DCMAKE_SKIP_BUILD_RPATH=ON'], check=True)
    subprocess.run(['cmake', '--build', str(build_dir)], check=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--build-dir', type=Path, required=True)
    parser.add_argument('--venv', type=Path, required=True)
    parser.add_argument('--sdk-root', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        build(args.build_dir, args.venv, args.sdk_root)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        print(f'[NATIVE-BUILD] FAILED: {exc}', file=sys.stderr)
        if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
            print(exc.stderr, file=sys.stderr)
        return exc.returncode if isinstance(exc, subprocess.CalledProcessError) and exc.returncode > 0 else 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
