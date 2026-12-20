"""Child for ``test_linux_native_dependency_origins``: the whole-process identity checks in a process that maps Qt and
nothing graphic, the state the core's pre-import check judges (the product loads the core before any Vulkan instance;
the suite's own process has a graphics backend running, whose WSL drivers report foreign inodes). Prints ``OK`` or the
problems; exit 0 only on OK."""
from __future__ import annotations

import mmap
import multiprocessing
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import PySide6.QtQuick  # noqa: E402,F401  (maps the bound Qt closure; no application, no window, no GPU)

from rendering.native.elf_check import read_elf  # noqa: E402
from rendering.native.linux_runtime import bound_pyside_origins, dependency_problems, mapped_libraries  # noqa: E402


def closure() -> list[str]:
    expected = bound_pyside_origins()
    loaded = mapped_libraries()
    problems = list(dependency_problems(read_elf(expected['libQt6Quick.so.6']), loaded, expected))
    problems += [f'{name} not mapped' for name in expected
                 if not any(image.facts and image.facts.soname == name for image in loaded)]
    return problems


def semaphore() -> list[str]:
    expected = bound_pyside_origins()
    # fork context creates the normal immediately-unlinked POSIX semaphore on Linux; no child is spawned.
    lock = multiprocessing.get_context('fork').Semaphore(1)
    with tempfile.TemporaryDirectory() as folder:
        data = Path(folder) / 'shared-data'
        data.write_bytes(b'fixture data'.ljust(mmap.PAGESIZE, b'\0'))
        with data.open('r+b') as handle, mmap.mmap(handle.fileno(), 0) as mapping:
            data.unlink()
            lines = Path('/proc/self/maps').read_text().splitlines()
            problems = []
            if not any('/dev/shm/sem.' in line and '(deleted)' in line and 'x' not in line.split()[1] for line in lines):
                problems.append('fixture must exercise an actual unlinked POSIX semaphore mapping')
            if not any(str(data) + ' (deleted)' in line for line in lines) or mapping[:7] != b'fixture':
                problems.append('fixture must exercise an actual deleted data mapping')
            if not lock.acquire(timeout=1):
                problems.append('the semaphore did not work')
            lock.release()
            loaded = mapped_libraries()
            if not any(image.facts and (image.facts.soname or '').startswith('libicudata.so') for image in loaded):
                problems.append('the actual Qt dependency closure must retain its data-only ICU ELF provider')
            problems += dependency_problems(read_elf(expected['libQt6Quick.so.6']), loaded, expected)
    return problems


if __name__ == '__main__':
    found = {'closure': closure, 'semaphore': semaphore}[sys.argv[1]]()
    print('OK' if not found else '\n'.join(found))
    sys.exit(0 if not found else 1)
