"""Read Linux native dependency/version facts without loading or executing an image.

Only the port's ELF64 little-endian amd64 shared-object target is admitted. Dynamic
tables are located through program headers, so section stripping is immaterial.
This reader does not establish symbol binding or substitute for origin validation.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path


class ElfFormatError(ValueError):
    """An unsupported or malformed native image; never a successful empty inventory."""


def numeric_version(value: str) -> tuple[int, ...]:
    """Bound conversion cost and normalize equivalent dotted release versions."""
    parts = value.split('.')
    if not 2 <= len(parts) <= 8 or any(not part.isascii() or not part.isdecimal() or len(part) > 10
                                     for part in parts):
        raise ElfFormatError('invalid or oversized dotted numeric version')
    numbers = list(map(int, parts))
    while len(numbers) > 2 and numbers[-1] == 0:
        numbers.pop()
    return tuple(numbers)


@dataclass(frozen=True)
class ElfFacts:
    needed: tuple[str, ...]
    soname: str | None
    rpath: str | None
    runpath: str | None
    version_needed: dict[str, frozenset[str]]
    version_defined: frozenset[str]

    def glibc_requirements(self) -> tuple[tuple[int, ...], ...]:
        """Numeric GLIBC requirements, excluding non-release names such as GLIBC_PRIVATE."""
        versions = set()
        for names in self.version_needed.values():
            for name in names:
                if name.startswith('GLIBC_'):
                    suffix = name.removeprefix('GLIBC_')
                    if suffix and all(part.isascii() and part.isdecimal() for part in suffix.split('.')):
                        versions.add(numeric_version(suffix))
        return tuple(sorted(versions))


def read_elf(path: Path) -> ElfFacts:
    """Inspect one file. Missing/read errors remain OSError; malformed ELF raises ElfFormatError."""
    return parse_elf(Path(path).read_bytes())


def parse_elf(data: bytes) -> ElfFacts:
    """Parse bounded on-disk structures, never zero-fill memory-only segment contents."""
    def unpack(fmt, offset):
        size = struct.calcsize(fmt)
        if offset < 0 or offset > len(data) - size:
            raise ElfFormatError(f'truncated ELF structure at {offset}')
        return struct.unpack_from(fmt, data, offset)

    header = unpack('<16sHHIQQQIHHHHHH', 0)
    ident, kind, machine, version, _entry, phoff, _shoff, _flags, ehsize, phsize, phnum, *_ = header
    if ident[:7] != b'\x7fELF\x02\x01\x01' or kind != 3 or machine != 62 or version != 1:
        raise ElfFormatError('expected ELF64 little-endian amd64 ET_DYN version 1')
    if ehsize != 64 or phsize != 56 or not 0 < phnum <= 1024:
        raise ElfFormatError('unsupported ELF/program-header size or extended count')
    if phoff < ehsize or phoff > len(data) - phsize * phnum:
        raise ElfFormatError('program-header table is outside the file')
    loads, dynamics = [], []
    for i in range(phnum):
        tag, _flags, offset, address, _physical, size, memory_size, _alignment = unpack('<IIQQQQQQ', phoff + i * phsize)
        if tag not in (1, 2):  # PT_LOAD, PT_DYNAMIC
            continue
        if size > memory_size or offset > len(data) - size:
            raise ElfFormatError('segment range exceeds its memory or file extent')
        if tag == 1:
            loads.append((address, size, offset))
        else:
            dynamics.append((offset, size))
    if not loads or len(dynamics) != 1:
        raise ElfFormatError('expected load segments and exactly one dynamic segment')

    def at(address, size):
        matches = {offset + address - base for base, extent, offset in loads
                   if base <= address and size <= extent and address - base <= extent - size}
        if len(matches) != 1:
            raise ElfFormatError(f'dynamic address {address:#x} has no unique file-backed range')
        return matches.pop()

    offset, size = dynamics[0]
    if size < 16 or size % 16:
        raise ElfFormatError('invalid dynamic segment size')
    tags: dict[int, list[int]] = {}
    terminated = False
    for pos in range(offset, offset + size, 16):
        tag, value = unpack('<qQ', pos)
        if tag == 0:
            terminated = True
            break
        tags.setdefault(tag, []).append(value)
    if not terminated:
        raise ElfFormatError('unterminated dynamic table')

    def one(tag, *, required=False):
        values = tags.get(tag, [])
        if len(values) > 1 or (required and not values):
            raise ElfFormatError(f'missing or duplicate dynamic tag {tag:#x}')
        return values[0] if values else None

    straddr, strsize = one(5, required=True), one(10, required=True)  # DT_STRTAB, DT_STRSZ
    if not strsize:
        raise ElfFormatError('empty dynamic string table')
    strings = at(straddr, strsize)
    string_cache: dict[int, str] = {}

    def string(index):
        if index in string_cache:
            return string_cache[index]
        if index < 0 or index >= strsize:
            raise ElfFormatError('dynamic string index is outside DT_STRSZ')
        # Bound repeated suffix scans and decoded-name storage on malformed files.
        # The controlled native payload admits dynamic names/search paths <= 4096 bytes.
        end = data.find(b'\0', strings + index, min(strings + strsize, strings + index + 4097))
        if end < 0:
            raise ElfFormatError('unterminated or oversized dynamic string')
        try:
            value = data[strings + index:end].decode('utf-8')
        except UnicodeDecodeError as exc:
            raise ElfFormatError('invalid UTF-8 dynamic string') from exc
        if not value:
            raise ElfFormatError('empty dependency/version/search-path string')
        string_cache[index] = value
        return value

    def optional_string(tag):
        value = one(tag)
        return None if value is None else string(value)

    needed = tuple(string(index) for index in tags.get(1, []))
    requirements: dict[str, set[str]] = {}
    definitions: set[str] = set()
    visited: set[int] = set()

    def version_record(fmt, address):
        size = struct.calcsize(fmt)
        offset = at(address, size)
        if address % 4 or offset % 4:
            raise ElfFormatError('unaligned GNU version record')
        # All records consist of 4-byte words. Reject cross-chain reuse/overlap;
        # total traversal is then bounded by the file rather than count products.
        words = set(range(offset // 4, (offset + size) // 4))
        if visited.intersection(words):
            raise ElfFormatError('overlapping GNU version records')
        visited.update(words)
        return unpack(fmt, offset)

    def table_pair(addr_tag, count_tag):
        address, count = one(addr_tag), one(count_tag)
        if (address is None) != (count is None) or (count is not None and not 0 < count <= len(data) // 16):
            raise ElfFormatError('missing or invalid GNU version table/count')
        return address, count or 0

    address, count = table_pair(0x6ffffffe, 0x6fffffff)  # DT_VERNEED, DT_VERNEEDNUM
    for i in range(count):
        version, aux_count, filename, aux, following = version_record('<HHIII', address)
        if version != 1 or not 0 < aux_count <= len(data) // 16 or aux < 16:
            raise ElfFormatError('invalid GNU version-needed record')
        provider = string(filename)
        if provider not in needed:
            raise ElfFormatError('GNU version requirement names an undeclared dependency')
        names = requirements.setdefault(provider, set())
        aux_address = address + aux
        for j in range(aux_count):
            _hash, _flags, _other, name, next_aux = version_record('<IHHII', aux_address)
            names.add(string(name))
            if (j + 1 < aux_count and next_aux < 16) or (j + 1 == aux_count and next_aux != 0):
                raise ElfFormatError('invalid GNU version-needed auxiliary chain')
            aux_address += next_aux
        if (i + 1 < count and following < 16) or (i + 1 == count and following != 0):
            raise ElfFormatError('invalid GNU version-needed chain')
        address += following

    # Linkers may point several definitions at one auxiliary chain (Debian 13's Mesa libgallium: the base
    # definition and its version node share the name record). A shared chain is read once, by its start and
    # length; any other reuse or overlap still refuses, so traversal stays bounded by the file.
    definition_chains: dict[int, tuple[int, str]] = {}
    address, count = table_pair(0x6ffffffc, 0x6ffffffd)  # DT_VERDEF, DT_VERDEFNUM
    for i in range(count):
        version, _flags, _index, aux_count, _hash, aux, following = version_record('<HHHHIII', address)
        if version != 1 or not 0 < aux_count <= len(data) // 8 or aux < 20:
            raise ElfFormatError('invalid GNU version-definition record')
        aux_address = address + aux
        shared = definition_chains.get(aux_address)
        if shared is not None:
            if shared[0] != aux_count:
                raise ElfFormatError('GNU version definitions share an auxiliary chain of another length')
            definitions.add(shared[1])
            aux_count = 0
        for j in range(aux_count):
            name, next_aux = version_record('<II', aux_address)
            if j == 0:  # Subsequent entries name inherited versions, not new definitions.
                definitions.add(string(name))
                definition_chains[aux_address] = (aux_count, string(name))
            else:
                string(name)
            if (j + 1 < aux_count and next_aux < 8) or (j + 1 == aux_count and next_aux != 0):
                raise ElfFormatError('invalid GNU version-definition auxiliary chain')
            aux_address += next_aux
        if (i + 1 < count and following < 20) or (i + 1 == count and following != 0):
            raise ElfFormatError('invalid GNU version-definition chain')
        address += following

    return ElfFacts(needed, optional_string(14), optional_string(15), optional_string(29),
                    {name: frozenset(versions) for name, versions in requirements.items()}, frozenset(definitions))
