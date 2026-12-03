"""Inventory ELF dependencies in a frozen Linux payload without loading it."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rendering.native.elf_check import parse_elf
from tools.linux_build import PROFILES
from tools.linux_native_inventory import facts_record


def inventory(payload: Path, profile: str, *, runner=subprocess.run, readelf: str = 'readelf') -> dict:
    root = payload.resolve(strict=True)
    if not root.is_dir() or profile not in PROFILES:
        raise ValueError("invalid payload directory or profile")
    binary = PROFILES[profile][1]
    required = (binary, 'rendering/native/_srpss_native_core.abi3.so')
    records = []

    def walk(directory: Path, ancestors: frozenset[Path]) -> None:
        resolved = directory.resolve(strict=True)
        if not resolved.is_relative_to(root):
            raise ValueError(f"payload symlink escapes root: {directory}")
        if resolved in ancestors:
            raise ValueError(f"payload symlink cycle: {directory}")
        for path in sorted(directory.iterdir()):
            target = path.resolve(strict=True)
            if not target.is_relative_to(root):
                raise ValueError(f"payload symlink escapes root: {path}")
            if path.is_dir():
                walk(path, ancestors | {resolved})
            elif path.is_file():
                with path.open('rb') as stream:
                    if stream.read(4) != b'\x7fELF':
                        continue
                    stream.seek(0)
                    data = stream.read()
                facts = facts_record(parse_elf(data))
                results = []
                for option in ('-d', '-l', '--version-info'):
                    result = runner([readelf, option, str(path)], capture_output=True, text=True, check=True)
                    results.append(result.stdout)
                matches = re.findall(r'Requesting program interpreter:\s*([^\]]+)\]', results[1])
                if len(matches) > 1:
                    raise ValueError(f"multiple ELF interpreters: {path}")
                records.append({'path': path.relative_to(root).as_posix(),
                                'sha256': hashlib.sha256(data).hexdigest(), **facts,
                                'interpreter': matches[0].strip() if matches else None})
            else:
                raise ValueError(f"unsupported payload entry: {path}")

    walk(root, frozenset())
    by_path = {entry['path']: entry for entry in records}
    if any(name not in by_path for name in required):
        raise ValueError('selected profile binary or native module missing or not ELF')
    candidates = {}
    for entry in records:
        for name in {Path(entry['path']).name, entry['soname']} - {None}:
            candidates.setdefault(name, []).append(entry['path'])
    needed = sorted({name for entry in records for name in entry['needed']})
    return {'schema_version': 1, 'payload_name': root.name, 'profile': profile,
            'files': records, 'bundled_candidates': dict(sorted(candidates.items())),
            'external_soname_requirements': [name for name in needed if name not in candidates],
            'feature_capabilities': ['pactl and parec with PulseAudio or PipeWire', 'D-Bus session for MPRIS',
                                     'host Vulkan ICD or OpenGL driver'],
            'limitations': ['Bundled names are candidates only; loader resolution and symbol binding are not verified.',
                            'Feature capabilities are audit inputs, not availability checks.']}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--payload', required=True, type=Path)
    parser.add_argument('--profile', required=True, choices=PROFILES)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--readelf', default='readelf', help='Explicit readelf executable or private inspection wrapper')
    args = parser.parse_args()
    try:
        result = inventory(args.payload, args.profile, readelf=args.readelf)
        args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(1, f'payload inventory failed: {exc}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
