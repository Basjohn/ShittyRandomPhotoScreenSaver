"""Actual Linux mapped-file identity controls; no native candidate is imported."""
import os

from rendering.native.elf_check import read_elf
from rendering.native.linux_runtime import bound_pyside_origins, dependency_problems, mapped_libraries


def test_bound_qt_dependency_closure_and_origins():
    expected = bound_pyside_origins()
    loaded = mapped_libraries()
    candidate = read_elf(expected['libQt6Quick.so.6'])
    assert dependency_problems(candidate, loaded, expected) == []
    assert all(any(image.facts and image.facts.soname == name for image in loaded) for name in expected)


def test_deleted_changed_and_escaped_map_paths_refuse(tmp_path):
    # Use a real Qt ELF to exercise file identity before the parser, with synthetic map metadata.
    expected = bound_pyside_origins()
    image = expected['libQt6Core.so.6'].resolve()
    stat = image.stat()
    device = f'{os.major(stat.st_dev):x}:{os.minor(stat.st_dev):x}'
    maps = tmp_path / 'maps'
    for suffix, inode in [(' (deleted)', stat.st_ino), ('', stat.st_ino + 1), ('\\012', stat.st_ino)]:
        maps.write_text(f'1000-2000 r-xp 00000000 {device} {inode} {image}{suffix}\n', encoding='utf-8')
        observed = mapped_libraries(maps)
        assert len(observed) == 1 and observed[0].facts is None and observed[0].error
