"""Inspect explicit ELF payload files and report dependency/version facts without executing them.

This is a build/audit receipt, not loader or renderer acceptance. The optional
mapped closure reuses the canonical runtime owner; no recursive directory scan,
ldd or candidate dynamic loading is performed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import platform
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rendering.native.elf_check import ElfFacts, ElfFormatError, numeric_version, parse_elf  # noqa: E402

_UBUNTU_GLIBC_IMAGES = ('libc.so.6', 'ld-linux-x86-64.so.2', 'libm.so.6', 'libresolv.so.2')


def facts_record(facts: ElfFacts) -> dict:
    """Stable JSON facts shared by the runner receipt and downloaded-byte comparison."""
    return {'needed': list(facts.needed), 'soname': facts.soname, 'rpath': facts.rpath, 'runpath': facts.runpath,
            'version_needed': {name: sorted(values) for name, values in facts.version_needed.items()},
            'version_defined': sorted(facts.version_defined)}


def facts_from_record(record: dict) -> ElfFacts:
    """Refuse malformed recorded facts before using the canonical dependency traversal."""
    def strings(value):
        return isinstance(value, list) and all(isinstance(s, str) and s for s in value) and len(set(value)) == len(value)
    needed, versions = record.get('needed'), record.get('version_needed')
    if (not strings(needed) or not strings(record.get('version_defined')) or not isinstance(versions, dict)
            or any(key not in needed or not strings(value) for key, value in versions.items())
            or any(record.get(key) is not None and not isinstance(record.get(key), str)
                   for key in ('soname', 'rpath', 'runpath'))):
        raise ElfFormatError('malformed recorded ELF facts')
    return ElfFacts(tuple(needed), record.get('soname'), record.get('rpath'), record.get('runpath'),
                    {key: frozenset(value) for key, value in versions.items()}, frozenset(record['version_defined']))


def glibc_problems(facts: ElfFacts, maximum: tuple[int, ...], provenance: dict | None = None) -> list[str]:
    """Apply the linked floor; proven Ubuntu glibc images may privately reference libc/loader."""
    problems = []
    versions = facts.glibc_requirements()
    if versions and max(versions) > maximum:
        problems.append(f"requires GLIBC_{'.'.join(map(str, max(versions)))}, above requested floor")
    for provider, names in facts.version_needed.items():
        for name in names:
            if not name.startswith('GLIBC_'):
                continue
            suffix = name[6:]
            if suffix and all(part.isascii() and part.isdecimal() for part in suffix.split('.')):
                continue
            allowed = (name == 'GLIBC_PRIVATE' and provenance is not None
                       and provenance.get('distribution') == 'ubuntu' and provenance.get('release') == '22.04'
                       and provenance.get('package') == 'libc6:amd64'
                       and isinstance(provenance.get('version'), str)
                       and provenance['version'].startswith('2.35-')
                       and provenance.get('file_list_verified') is True
                       and provenance.get('package_bytes_verified') is True
                       and facts.soname in _UBUNTU_GLIBC_IMAGES
                       and provider in ('libc.so.6', 'ld-linux-x86-64.so.2'))
            if not allowed:
                problems.append(f'non-release GLIBC requirement: {name}')
    return problems


def _system_provenance(image, system: dict) -> dict | None:
    """Prove registered package bytes for the observed Ubuntu glibc system images."""
    if ((system.get('distribution'), system.get('release')) != ('ubuntu', '22.04')
            or image.facts.soname not in _UBUNTU_GLIBC_IMAGES):
        return None
    try:
        listing = subprocess.run(['dpkg-query', '--control-show', 'libc6:amd64', 'md5sums'],
                                 check=True, capture_output=True, text=True)
        registered = [line.split(maxsplit=1) for line in listing.stdout.splitlines()]
        matches = [digest for digest, name in registered if Path('/' + name).resolve() == image.path]
        if len(matches) != 1:
            return None
        data = image.path.read_bytes()
        if (hashlib.sha256(data).hexdigest() != image.sha256
                or hashlib.md5(data, usedforsecurity=False).hexdigest() != matches[0]):
            return None
        version = subprocess.run(['dpkg-query', '-W', '-f=${Version}', 'libc6:amd64'], check=True,
                                 capture_output=True, text=True).stdout.strip()
        return {**system, 'package': 'libc6:amd64', 'version': version,
                'file_list_verified': True, 'package_bytes_verified': True}
    except (OSError, ValueError, subprocess.CalledProcessError):
        return None  # A private reference will be refused without this explicit proof.


def inventory(paths: list[Path], max_glibc: tuple[int, ...] | None = None, *, loaded_pyside: bool = False) -> dict:
    if max_glibc is not None:
        max_glibc = numeric_version('.'.join(map(str, max_glibc)))
    files = []
    dependency_context = None
    system = None
    if loaded_pyside:
        if sys.platform != 'linux':
            raise ElfFormatError('mapped PySide dependency checks require Linux')
        from rendering.native.linux_runtime import bound_pyside_origins, dependency_closure, mapped_libraries
        expected = bound_pyside_origins()  # Bind Qt before the single map observation.
        dependency_context = mapped_libraries(), expected
        release = platform.freedesktop_os_release()
        libc_name, libc_version = platform.libc_ver()
        system = {'distribution': release.get('ID'), 'release': release.get('VERSION_ID'),
                  'architecture': platform.machine().lower(), 'libc': libc_name, 'libc_version': libc_version}
    for path in paths:
        item = {'path': str(path.resolve()), 'problems': []}
        try:
            data = path.read_bytes()
            facts = parse_elf(data)
            item.update(facts_record(facts))
            versions = facts.glibc_requirements()
            item['max_glibc_needed'] = '.'.join(map(str, max(versions))) if versions else None
            item['sha256'] = hashlib.sha256(data).hexdigest()
            if dependency_context is not None:
                closure, problems = dependency_closure(facts, *dependency_context)
                item['problems'].extend(problems)
                item['providers'] = []
                for image in closure:
                    provenance = _system_provenance(image, system)
                    provider = {'path': str(image.path), 'sha256': image.sha256, **facts_record(image.facts),
                                'provenance': provenance}
                    provider['problems'] = glibc_problems(image.facts, max_glibc, provenance) if max_glibc else []
                    item['problems'].extend(f'{image.path}: {problem}' for problem in provider['problems'])
                    item['providers'].append(provider)
            if max_glibc is not None:
                item['problems'].extend(glibc_problems(facts, max_glibc))
        except (OSError, ElfFormatError) as exc:
            item['problems'].append(f'{type(exc).__name__}: {exc}')
        files.append(item)
    report = {'schema': 1, 'kind': 'elf-file-inventory', 'max_glibc': max_glibc, 'loaded_pyside': loaded_pyside,
              'files': files, 'ok': bool(files) and all(not item['problems'] for item in files),
              'limits': 'Explicit files only; no resolved dependency closure, symbol-binding, import or renderer proof.'}
    if dependency_context is not None:
        loaded, expected = dependency_context
        report['system'] = system
        report['expected_qt_origins'] = {name: str(path) for name, path in expected.items()}
        report['mapped_images'] = [{'path': str(image.path), 'address': image.address, 'sha256': image.sha256,
                                    'soname': image.facts.soname if image.facts else None, 'error': image.error}
                                   for image in loaded]
        report['limits'] = ('Resolved NEEDED provider closure/version/floor and source/venv Qt origins checked; '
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
