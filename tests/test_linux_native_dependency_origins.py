"""Actual Linux mapped-file identity controls; no native candidate is imported."""
import os

from rendering.native.linux_runtime import bound_pyside_origins, mapped_libraries


def _child(check: str) -> None:
    """The whole-process check in a child that maps Qt and nothing graphic (``linux_mapped_identity_child.py``)."""
    import subprocess
    import sys
    from pathlib import Path

    child = Path(__file__).with_name('linux_mapped_identity_child.py')
    done = subprocess.run([sys.executable, str(child), check], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0 and done.stdout.strip() == 'OK', done.stdout + done.stderr


def test_bound_qt_dependency_closure_and_origins():
    _child('closure')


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


def test_live_posix_semaphore_and_deleted_data_mapping_do_not_poison_qt_origins():
    _child('semaphore')


def test_executable_jit_memfd_is_judged_by_its_mapped_bytes(tmp_path):
    maps = tmp_path / 'maps'
    maps.write_text('7f0000000000-7f0000001000 r-xp 00000000 00:01 4242 /memfd:JITCode:QtQml (deleted)\n',
                    encoding='utf-8')
    assert mapped_libraries(maps, mapped_header=lambda address: b'\x55\x48\x89\xe5') == ()
    for header in (lambda address: b'\x7fELF', lambda address: (_ for _ in ()).throw(OSError('unreadable'))):
        images = mapped_libraries(maps, mapped_header=header)
        assert len(images) == 1 and images[0].error and images[0].facts is None


def test_deleted_nonexecutable_elf_mapping_is_not_ignored(tmp_path):
    import mmap

    data = tmp_path / 'deleted-elf'
    data.write_bytes(b'\x7fELF'.ljust(mmap.PAGESIZE, b'\0'))
    with data.open('rb') as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ):
        data.unlink()
        images = [image for image in mapped_libraries() if image.path == data]
        assert len(images) == 1 and images[0].error and images[0].facts is None
