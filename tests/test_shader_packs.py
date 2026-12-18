"""Baked shader packs are read from disk once per file version (rendering/native/shader_packs.py).

A program build on the GUI thread re-read its pack every time (operator's run, 18 Dec: 109 ms in Neon Lake's pack read);
a pack is now kept with its size and modification time, and a rebaked pack is read again.
"""
from __future__ import annotations

import os

import pytest

from rendering.native import shader_packs


def test_a_pack_is_read_once_and_again_after_a_rebake(tmp_path, monkeypatch):
    path = tmp_path / "pass.frag.qsb"
    path.write_bytes(b"first")
    reads = []
    original = type(path).read_bytes

    def counting(self):
        reads.append(self)
        return original(self)
    monkeypatch.setattr(type(path), "read_bytes", counting)
    assert shader_packs.read_pack(path, "bake it") == b"first"
    assert shader_packs.read_pack(path, "bake it") == b"first"
    assert len(reads) == 1
    path.write_bytes(b"second, rebaked")
    stat = os.stat(path)
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))
    assert shader_packs.read_pack(path, "bake it") == b"second, rebaked"
    assert len(reads) == 2


def test_a_missing_pack_names_its_remedy(tmp_path):
    with pytest.raises(FileNotFoundError, match="absent.qsb is missing: run the baker"):
        shader_packs.read_pack(tmp_path / "absent.qsb", "run the baker")


def test_every_mode_pack_reader_goes_through_it():
    from rendering.native import (extruded_bubble_shaders, extruded_spectrum_shaders, program_values,
                                  shockwave_grid_shaders, sphere_shaders)
    import inspect

    for module in (extruded_bubble_shaders, extruded_spectrum_shaders, shockwave_grid_shaders, sphere_shaders):
        source = inspect.getsource(module.pack)
        assert "folder_pack" in source and "read_bytes" not in source and "resolve()" not in source
    assert "read_pack" in inspect.getsource(program_values.mode_fragment_pack)
