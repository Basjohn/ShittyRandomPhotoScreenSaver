"""Inspect explicit ELF payload files and report dependency/version facts without executing them.

This is a build/audit receipt, not loader or renderer acceptance. No recursive
directory scan, dependency resolution, ldd or dynamic loading is performed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rendering.native.elf_check import ElfFormatError, numeric_version, parse_elf  # noqa: E402


def inventory(paths: list[Path], max_glibc: tuple[int, ...] | None = None, *, loaded_pyside: bool = False) -> dict:
    if max_glibc is not None:
        max_glibc = numeric_version('.'.join(map(str, max_glibc)))
    files = []
    dependency_context = None
    if loaded_pyside:
        if sys.platform != 'linux':
            raise ElfFormatError('mapped PySide dependency checks require Linux')
        from rendering.native.linux_runtime import bound_pyside_origins, dependency_problems, mapped_libraries
        expected = bound_pyside_origins()  # Bind Qt before the single map observation.
        dependency_context = mapped_libraries(), expected
    for path in paths:
        item = {'path': str(path.resolve()), 'problems': []}
        try:
            data = path.read_bytes()
            facts = parse_elf(data)
            item.update(asdict(facts))
            item['version_needed'] = {name: sorted(versions) for name, versions in facts.version_needed.items()}
            item['version_defined'] = sorted(facts.version_defined)
            versions = facts.glibc_requirements()
            item['max_glibc_needed'] = '.'.join(map(str, max(versions))) if versions else None
            item['sha256'] = hashlib.sha256(data).hexdigest()
            if dependency_context is not None:
                item['problems'].extend(dependency_problems(facts, *dependency_context))
            if max_glibc is not None:
                if versions and max(versions) > max_glibc:
                    item['problems'].append(f"requires GLIBC_{item['max_glibc_needed']}, above requested floor")
                special = sorted({name for names in facts.version_needed.values() for name in names
                                  if name.startswith('GLIBC_') and not all(
                                      part.isascii() and part.isdecimal() for part in name[6:].split('.'))})
                if special:
                    item['problems'].append(f'non-release GLIBC requirements: {special}')
        except (OSError, ElfFormatError) as exc:
            item['problems'].append(f'{type(exc).__name__}: {exc}')
        files.append(item)
    report = {'schema': 1, 'kind': 'elf-file-inventory', 'max_glibc': max_glibc, 'loaded_pyside': loaded_pyside,
              'files': files, 'ok': bool(files) and all(not item['problems'] for item in files),
              'limits': 'Explicit files only; no resolved dependency closure, symbol-binding, import or renderer proof.'}
    if dependency_context is not None:
        loaded, expected = dependency_context
        report['expected_qt_origins'] = {name: str(path) for name, path in expected.items()}
        report['mapped_images'] = [{'path': str(image.path), 'address': image.address, 'sha256': image.sha256,
                                    'soname': image.facts.soname if image.facts else None, 'error': image.error}
                                   for image in loaded]
        report['limits'] = ('Mapped dependency/version closure and source/venv Qt origins checked; '
                            'no symbol-binding, candidate import, frozen-layout or renderer proof.')
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('files', nargs='+', type=Path)
    parser.add_argument('--max-glibc', help='reject numeric GLIBC requirements above this dotted version')
    parser.add_argument('--json', type=Path, help='write the same receipt to this file')
    parser.add_argument('--loaded-pyside', action='store_true',
                        help='Linux: bind PySide Qt, verify mapped origins and NEEDED/version closure; no candidate import')
    args = parser.parse_args(argv)
    floor = None
    if args.max_glibc:
        try:
            floor = numeric_version(args.max_glibc)
        except ElfFormatError as exc:
            parser.error(f'--max-glibc: {exc}')
    try:
        report = inventory(args.files, floor, loaded_pyside=args.loaded_pyside)
    except (OSError, ElfFormatError, ImportError) as exc:
        report = {'ok': False, 'problems': [f'{type(exc).__name__}: {exc}']}
    output = json.dumps(report, indent=2) + '\n'
    print(output, end='')
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(output, encoding='utf-8')
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
