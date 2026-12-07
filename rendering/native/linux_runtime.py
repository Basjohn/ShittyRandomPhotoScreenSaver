"""Linux pre-import dependency facts: inspect already mapped files, never load a candidate.

This supports the canonical runtime-check boundary. Qt-origin admission covers
explicit wheel and Nuitka layouts; actual frozen execution remains a separate gate.
"""
from __future__ import annotations

import os
import hashlib
import sys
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


def _mapped_header(address: str) -> bytes:
    """Observe four current mapped bytes in this process, not the vanished backing file."""
    with open('/proc/self/mem', 'rb', buffering=0) as memory:
        return os.pread(memory.fileno(), 4, int(address.split('-')[0], 16))


def mapped_libraries(maps_file: Path = Path('/proc/self/maps'), *, mapped_header=None) -> tuple[MappedLibrary, ...]:
    """One observation per offset-zero ELF header mapping, with stale image identity refused.

    Include data-only ELF dependencies. For an unavailable non-executable group,
    ignore only a mapped header positively observed as non-ELF. Executable groups
    remain strict. Separate header mappings remain ambiguous, including namespaces.
    Ignore positively non-ELF data and
    the running interpreter, which is not a DT_NEEDED provider for our abi3 module.
    """
    result = []
    cache = {}
    unavailable_groups = set()
    read_header = _mapped_header if mapped_header is None else mapped_header
    executable = Path('/proc/self/exe').resolve(strict=True)
    mappings = []
    executable_groups = set()
    for line in maps_file.read_text(encoding='utf-8').splitlines():
        parts = line.split(maxsplit=5)
        if len(parts) != 6 or not parts[5].startswith('/'):
            continue
        address, permissions, _offset, device, inode, reported = parts
        mappings.append(parts)
        if 'x' in permissions:
            executable_groups.add((reported, device, inode))
    for address, _permissions, _offset, device, inode, reported in mappings:
        if int(_offset, 16) != 0:
            continue
        # proc maps escapes newlines as octal. Refuse escaped path spellings rather
        # than guessing which on-disk file a literal backslash refers to.
        path = Path(reported.removesuffix(' (deleted)'))
        key = (reported, device, inode)
        if key not in cache:
            unavailable = False
            try:
                if reported.endswith(' (deleted)') or '\\' in reported:
                    unavailable = True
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
                if unavailable or isinstance(exc, OSError):
                    unavailable_groups.add(key)
        canonical, facts, error, digest = cache[key]
        # An anonymous memory file is never a library on disk; executable ones are JIT code (Qt's QML JIT maps
        # ``/memfd:JITCode:QtQml (deleted)``), judged by their mapped bytes like unavailable data.
        anonymous = reported.startswith('/memfd:')
        if error and key in unavailable_groups and (anonymous or key not in executable_groups):
            try:
                header = read_header(address)
                if len(header) == 4 and header != b'\x7fELF':
                    continue
            except (OSError, ValueError):
                pass  # unreadable mapped bytes cannot establish non-ELF data
        if facts is not None or error:
            result.append(MappedLibrary(canonical, address, facts, error, digest))
    return tuple(result)


def dependency_closure(candidate: ElfFacts, loaded: tuple[MappedLibrary, ...],
                       expected_qt: dict[str, Path], *, verify_paths: bool = True
                       ) -> tuple[tuple[MappedLibrary, ...], list[str]]:
    """Validate the transitive NEEDED/version closure solely against unique mapped SONAMEs.

    Qt's expected origins come from the already-bound PySide package, not from
    the candidate's search paths. A missing library is refused before dlopen.
    Return only resolved NEEDED providers. Receipt validation compares recorded
    paths lexically with verify_paths=False; runtime admission resolves real files.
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
            matches_path = (image is None or
                            (image.path.resolve(strict=True) == expected.resolve(strict=True) if verify_paths else
                             image.path.as_posix() == expected.as_posix()))
            if not matches_path:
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
    return tuple(selected[name] for name in sorted(visited)), list(dict.fromkeys(problems))


def dependency_problems(candidate: ElfFacts, loaded: tuple[MappedLibrary, ...],
                        expected_qt: dict[str, Path]) -> list[str]:
    """The canonical pre-import refusal list, using the same resolved closure as build receipts."""
    return dependency_closure(candidate, loaded, expected_qt)[1]


def bound_pyside_origins() -> dict[str, Path]:
    """Bind four Qt components and name their explicit wheel or Nuitka distribution layout."""
    import PySide6
    from PySide6 import QtCore, QtGui, QtQml, QtQuick  # noqa: F401

    package = Path(PySide6.__file__).resolve().parent
    if '__compiled__' in globals():
        distribution = Path(__file__).resolve().parents[2]
        if (Path(sys.executable).resolve().parent != distribution
                or package != distribution / 'PySide6'):
            raise ElfFormatError('frozen Qt roots disagree with the native package and executable')
        prefix = distribution
    else:
        prefix = package / 'Qt' / 'lib'
    return {f'libQt6{name}.so.6': prefix / f'libQt6{name}.so.6' for name in ('Core', 'Gui', 'Qml', 'Quick')}


def check_file(path: Path) -> list[str]:
    """Canonical pre-import check for a Linux candidate, without executing it."""
    from .elf_check import read_elf

    expected = bound_pyside_origins()
    return dependency_problems(read_elf(path), mapped_libraries(), expected)


def module_problems(info: dict, imported_path: Path) -> list[str]:
    """Check native-reported identity against independently inspected mapped source/venv images."""
    problems = []
    if info.get('platform') != 'linux' or info.get('architecture') != 'x86_64':
        problems.append('native platform/architecture is not Linux x86_64')
    compiler = info.get('compiler')
    if (not isinstance(compiler, dict) or compiler.get('id') not in ('gcc', 'clang')
            or not isinstance(compiler.get('version'), str) or not compiler['version'].strip()
            or any(type(compiler.get(key)) is not int or compiler[key] < (1 if key == 'major' else 0)
                   for key in ('major', 'minor', 'patch'))):
        problems.append('missing or unsupported native Linux compiler metadata')
    stdlib = info.get('stdlib_compiled')
    if (not isinstance(stdlib, dict) or stdlib.get('id') != 'libstdc++'
            or type(stdlib.get('headers_release')) is not int or stdlib['headers_release'] <= 0
            or type(stdlib.get('headers_date')) is not int or stdlib['headers_date'] <= 0
            or type(stdlib.get('cxx11_abi')) is not int or stdlib['cxx11_abi'] not in (0, 1)):
        problems.append('missing or unsupported native C++ header metadata')
    own = info.get('module_path')
    try:
        if info.get('module_path_error') or not isinstance(own, str) or not Path(own).is_absolute():
            raise ValueError('native module reports no valid absolute own-image path')
        if Path(own).resolve(strict=True) != imported_path.resolve(strict=True):
            raise ValueError('native own-image path differs from the imported module')
    except (OSError, ValueError) as exc:
        problems.append(f'own module origin: {exc}')

    expected_qt = bound_pyside_origins()
    loaded = mapped_libraries()
    from .loader import linux_module_filenames
    data = imported_path.read_bytes()
    facts = parse_elf(data)
    own_images = [image for image in loaded if image.path.resolve() == imported_path.resolve()]
    if (imported_path.name not in linux_module_filenames()
            or imported_path.resolve() in {path.resolve() for path in expected_qt.values()}
            or len(own_images) != 1 or own_images[0].error or own_images[0].facts != facts
            or own_images[0].sha256 != hashlib.sha256(data).hexdigest()):
        problems.append('own module must be one independently mapped native extension with matching ELF/hash facts')
    problems.extend(dependency_problems(facts, loaded, expected_qt))
    reported = info.get('loaded_modules')
    statuses = info.get('loaded_module_status')
    candidates = info.get('loaded_module_candidates')
    if not all(isinstance(value, dict) for value in (reported, statuses, candidates)):
        return [*problems, 'native loaded-image origins/status/candidates are missing']
    required = (*expected_qt, 'libstdc++.so.6', 'libgcc_s.so.1', 'libc.so.6')
    for name in (*required, 'libvulkan.so.1'):
        state = statuses.get(name)
        entries = candidates.get(name)
        matches = [image for image in loaded if image.facts is not None and image.facts.soname == name]
        if (name == 'libvulkan.so.1' and not matches and isinstance(state, dict)
                and state.get('state') == 'not_loaded' and entries == [] and reported.get(name) is None):
            continue  # The Vulkan loader is opened only when the Vulkan backend creates its instance.
        if (not isinstance(state, dict) or state.get('state') != 'available'
                or not isinstance(entries, list) or len(entries) != 1 or len(matches) != 1):
            problems.append(f'{name}: native and independent origins must both be unique and available')
            continue
        entry = entries[0]
        try:
            if not isinstance(entry, dict) or entry.get('error') or not isinstance(reported.get(name), str):
                raise ValueError('native origin is invalid')
            paths = (reported[name], entry.get('path'))
            if any(not isinstance(path, str) or not Path(path).is_absolute()
                   or Path(path).resolve(strict=True) != matches[0].path.resolve(strict=True) for path in paths):
                raise ValueError('native origin differs from independently mapped image')
        except (OSError, ValueError) as exc:
            problems.append(f'{name}: {exc}')
    return list(dict.fromkeys(problems))
