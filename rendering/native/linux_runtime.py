"""Linux pre-import dependency facts: inspect already mapped files, never load a candidate.

This supports the canonical runtime-check boundary; the Linux module loader is
still held separately. Current Qt-origin admission covers source/venv packages.
"""
from __future__ import annotations

import os
import hashlib
from dataclasses import dataclass
from pathlib import Path

from .elf_check import ElfFacts, ElfFormatError, parse_elf


@dataclass(frozen=True)
class MappedLibrary:
    path: Path
    address: str
    facts: ElfFacts | None
    error: str | None = None
    sha256: str | None = None


def mapped_libraries(maps_file: Path = Path('/proc/self/maps')) -> tuple[MappedLibrary, ...]:
    """One observation per offset-zero ELF header mapping, with stale file identity refused.

    Include data-only ELF dependencies. Separate header mappings of a SONAME are
    ambiguous, including multiple namespaces. Ignore positively non-ELF data and
    the running interpreter, which is not a DT_NEEDED provider for our abi3 module.
    """
    result = []
    cache = {}
    executable = Path('/proc/self/exe').resolve(strict=True)
    for line in maps_file.read_text(encoding='utf-8').splitlines():
        parts = line.split(maxsplit=5)
        if len(parts) != 6 or not parts[5].startswith('/'):
            continue
        address, _permissions, _offset, device, inode, reported = parts
        if int(_offset, 16) != 0:
            continue
        # proc maps escapes newlines as octal. Refuse escaped path spellings rather
        # than guessing which on-disk file a literal backslash refers to.
        path = Path(reported.removesuffix(' (deleted)'))
        key = (reported, device, inode)
        if key not in cache:
            try:
                if reported.endswith(' (deleted)') or '\\' in reported:
                    raise ElfFormatError('deleted or escaped mapped path')
                major, minor = (int(part, 16) for part in device.split(':'))
                canonical = path.resolve(strict=True)
                if canonical == executable:
                    cache[key] = canonical, None, None, None
                    continue
                with canonical.open('rb') as handle:
                    before = os.fstat(handle.fileno())
                    if before.st_ino != int(inode) or (os.major(before.st_dev), os.minor(before.st_dev)) != (major, minor):
                        raise ElfFormatError('mapped inode/device differs from the inspected file')
                    magic = handle.read(4)
                    data = magic + handle.read() if magic == b'\x7fELF' else b''
                    after = os.fstat(handle.fileno())
                    if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                        raise ElfFormatError('mapped file changed while being inspected')
                facts = parse_elf(data) if data else None
                cache[key] = canonical, facts, None, hashlib.sha256(data).hexdigest() if data else None
            except (OSError, ValueError) as exc:
                cache[key] = path, None, f'{type(exc).__name__}: {exc}', None
        canonical, facts, error, digest = cache[key]
        if facts is not None or error:
            result.append(MappedLibrary(canonical, address, facts, error, digest))
    return tuple(result)


def dependency_problems(candidate: ElfFacts, loaded: tuple[MappedLibrary, ...],
                        expected_qt: dict[str, Path]) -> list[str]:
    """Validate the transitive NEEDED/version closure solely against unique mapped SONAMEs.

    Qt's expected origins come from the already-bound PySide package, not from
    the candidate's search paths. A missing library is refused before dlopen.
    """
    problems = [f'uninspectable mapped image {image.path}: {image.error}' for image in loaded if image.error]
    selected: dict[str, MappedLibrary] = {}

    def resolve(name):
        if '/' in name or '\\' in name:
            problems.append(f'non-SONAME dependency is unsupported: {name}')
            return None
        if name in selected:
            return selected[name]
        matches = [image for image in loaded if image.facts is not None and image.facts.soname == name]
        if len(matches) != 1:
            invalid = [image for image in loaded if image.error and (image.path.name == name
                       or image.path.name.startswith(name + '.'))]
            detail = f'; unreadable mapped candidate: {invalid[0].error}' if invalid else ''
            problems.append(f'{name}: expected one already-mapped image, found {len(matches)}{detail}')
            return None
        image = matches[0]
        if image.error:
            problems.append(f'{name}: {image.error}')
            return None
        selected[name] = image
        return image

    if not expected_qt:
        problems.append('no expected bound PySide Qt origins')
    for name, expected in expected_qt.items():
        image = resolve(name)
        try:
            if image is not None and image.path.resolve(strict=True) != expected.resolve(strict=True):
                problems.append(f'{name}: loaded from {image.path}, expected bound PySide library {expected}')
        except OSError as exc:
            problems.append(f'{name}: origin cannot be checked: {exc}')

    pending = [candidate]
    visited = set()
    while pending:
        facts = pending.pop()
        for name in facts.needed:
            image = resolve(name)
            if image is None:
                continue
            missing = facts.version_needed.get(name, frozenset()) - image.facts.version_defined
            if missing:
                problems.append(f'{name} at {image.path} lacks required versions: {", ".join(sorted(missing))}')
            if name not in visited:
                visited.add(name)
                pending.append(image.facts)
    return list(dict.fromkeys(problems))


def bound_pyside_origins() -> dict[str, Path]:
    """Bind the existing four Qt components without a GUI application, then name source/venv Qt files."""
    import PySide6
    from PySide6 import QtCore, QtGui, QtQml, QtQuick  # noqa: F401

    prefix = Path(PySide6.__file__).resolve().parent / 'Qt' / 'lib'
    return {f'libQt6{name}.so.6': prefix / f'libQt6{name}.so.6' for name in ('Core', 'Gui', 'Qml', 'Quick')}
