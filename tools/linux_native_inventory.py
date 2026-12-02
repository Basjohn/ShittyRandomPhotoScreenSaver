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


def inventory(paths: list[Path], max_glibc: tuple[int, ...] | None = None) -> dict:
    if max_glibc is not None:
        max_glibc = numeric_version('.'.join(map(str, max_glibc)))
    files = []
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
    return {'schema': 1, 'kind': 'elf-file-inventory', 'max_glibc': max_glibc,
            'files': files, 'ok': bool(files) and all(not item['problems'] for item in files),
            'limits': 'Explicit files only; no resolved dependency closure, symbol-binding, import or renderer proof.'}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('files', nargs='+', type=Path)
    parser.add_argument('--max-glibc', help='reject numeric GLIBC requirements above this dotted version')
    parser.add_argument('--json', type=Path, help='write the same receipt to this file')
    args = parser.parse_args(argv)
    floor = None
    if args.max_glibc:
        try:
            floor = numeric_version(args.max_glibc)
        except ElfFormatError as exc:
            parser.error(f'--max-glibc: {exc}')
    report = inventory(args.files, floor)
    output = json.dumps(report, indent=2) + '\n'
    print(output, end='')
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(output, encoding='utf-8')
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
