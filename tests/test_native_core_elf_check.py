"""File-format controls for the Linux native inventory, portable and GPU-free."""
import struct

import pytest

from rendering.native.elf_check import ElfFormatError, numeric_version, parse_elf
from tools.linux_native_inventory import inventory, main


def _image():
    data = bytearray(1024)
    struct.pack_into('<16sHHIQQQIHHHHHH', data, 0, b'\x7fELF\x02\x01\x01' + b'\0' * 9,
                     3, 62, 1, 0, 64, 0, 0, 64, 56, 2, 0, 0, 0)
    struct.pack_into('<IIQQQQQQ', data, 64, 1, 4, 0, 0x1000, 0, len(data), len(data), 4096)
    strings = b'\0libc.so.6\0GLIBC_2.35\0module.so\0$ORIGIN\0MODULE_1\0'
    def index(value):
        return strings.index(value.encode() + b'\0')
    data[512:512 + len(strings)] = strings
    tags = [(5, 0x1200), (10, len(strings)), (1, index('libc.so.6')),
            (14, index('module.so')), (29, index('$ORIGIN')),
            (0x6ffffffe, 0x1280), (0x6fffffff, 1), (0x6ffffffc, 0x12c0), (0x6ffffffd, 1), (0, 0)]
    struct.pack_into('<IIQQQQQQ', data, 120, 2, 4, 256, 0x1100, 0, len(tags) * 16, len(tags) * 16, 8)
    for i, pair in enumerate(tags):
        struct.pack_into('<qQ', data, 256 + i * 16, *pair)
    struct.pack_into('<HHIII', data, 640, 1, 1, index('libc.so.6'), 16, 0)
    struct.pack_into('<IHHII', data, 656, 0, 0, 2, index('GLIBC_2.35'), 0)
    struct.pack_into('<HHHHIII', data, 704, 1, 0, 2, 1, 0, 20, 0)
    struct.pack_into('<II', data, 724, index('MODULE_1'), 0)
    return data


def test_sectionless_image_dependencies_and_version_tables():
    facts = parse_elf(_image())
    assert facts.needed == ('libc.so.6',)
    assert facts.soname == 'module.so' and facts.runpath == '$ORIGIN' and facts.rpath is None
    assert facts.version_needed == {'libc.so.6': frozenset({'GLIBC_2.35'})}
    assert facts.version_defined == frozenset({'MODULE_1'})
    assert facts.glibc_requirements() == ((2, 35),)


@pytest.mark.parametrize('mutate', [
    lambda b: b.__setitem__(4, 1),  # ELF32
    lambda b: struct.pack_into('<H', b, 18, 183),  # another architecture
    lambda b: struct.pack_into('<Q', b, 32, len(b)),  # truncated program table
    lambda b: struct.pack_into('<Q', b, 256 + 8, 0x99999),  # unbacked strings
    lambda b: struct.pack_into('<Q', b, 256 + 9 * 16, 1),  # no DT_NULL
    lambda b: struct.pack_into('<I', b, 668, 16),  # unterminated auxiliary chain
    lambda b: struct.pack_into('<I', b, 652, 16),  # unterminated needed chain
    lambda b: struct.pack_into('<I', b, 716, 0xffffffff),  # version definition aux outside file
])
def test_malformed_images_refuse(mutate):
    data = _image()
    mutate(data)
    with pytest.raises(ElfFormatError):
        parse_elf(data)


def test_truncated_headers_and_memory_only_strings_refuse():
    with pytest.raises(ElfFormatError):
        parse_elf(b'\x7fELF')
    data = _image()
    struct.pack_into('<Q', data, 64 + 32, 500)  # file-backed load extent ends before dynstr
    with pytest.raises(ElfFormatError):
        parse_elf(data)


def test_inventory_floor_and_cli_are_falsifiable(tmp_path):
    image = tmp_path / 'module.so'
    image.write_bytes(_image())
    assert inventory([image], (2, 35))['ok']
    assert not inventory([image], (2, 34))['ok']
    assert not inventory([])['ok']
    assert not inventory([tmp_path / 'missing.so'])['ok']
    output = tmp_path / 'receipt.json'
    assert main([str(image), '--max-glibc', '2.35', '--json', str(output)]) == 0
    assert output.is_file()


def test_numeric_version_bounds_and_equivalence():
    assert numeric_version('2.35.0') == numeric_version('2.35')
    with pytest.raises(ElfFormatError):
        numeric_version('2.' + '3' * 5000)
    with pytest.raises(ElfFormatError):
        numeric_version('2.35.PRIVATE')


def test_reused_version_chain_nodes_refuse():
    data = _image()
    struct.pack_into('<Q', data, 256 + 6 * 16 + 8, 2)  # VERNEEDNUM=2
    struct.pack_into('<I', data, 652, 32)  # next record at 672
    struct.pack_into('<HHIII', data, 672, 1, 1, 1, 16, 0)
    struct.pack_into('<IHHII', data, 688, 0, 0, 2, 11, 0)  # overlaps definition at 704 only if count extends
    # Make the first chain consume the following record's storage.
    struct.pack_into('<H', data, 642, 2)
    struct.pack_into('<I', data, 668, 16)
    with pytest.raises(ElfFormatError):
        parse_elf(data)


def _shared_definition_aux_image(second_aux_count=1):
    """Two version definitions naming one Verdaux record, as Debian 13's Mesa ``libgallium`` carries them (its
    base definition and its version node share the name record)."""
    data = _image()
    struct.pack_into('<Q', data, 256 + 8 * 16 + 8, 2)  # VERDEFNUM=2
    struct.pack_into('<HHHHIII', data, 704, 1, 1, 1, 1, 0, 40, 20)  # base definition, aux at 744, next at 724
    struct.pack_into('<HHHHIII', data, 724, 1, 0, 2, second_aux_count, 0, 20, 0)  # version node, the same aux
    struct.pack_into('<II', data, 744, data[512:].index(b'MODULE_1\0'), 0)
    return data


def test_version_definitions_sharing_one_name_record_parse():
    facts = parse_elf(_shared_definition_aux_image())
    assert facts.version_defined == frozenset({'MODULE_1'})


def test_a_shared_definition_chain_of_another_length_refuses():
    with pytest.raises(ElfFormatError):
        parse_elf(_shared_definition_aux_image(second_aux_count=2))


def test_receipt_hash_and_facts_use_one_file_read(tmp_path, monkeypatch):
    from pathlib import Path
    calls = []
    image = tmp_path / 'module.so'
    image.write_bytes(_image())
    original = Path.read_bytes
    def read(path):
        calls.append(path)
        assert len(calls) == 1
        return original(path)
    monkeypatch.setattr(Path, 'read_bytes', read)
    assert inventory([image])['ok'] and calls == [image]
