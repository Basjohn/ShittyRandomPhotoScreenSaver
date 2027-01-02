"""``owner_render_parity.SceneMirror`` reads the hidden host once per drawn frame and cuts every region from that read.

The hidden display host's ``read`` draws a frame of its own before it reads back, so a second read in one mirror frame
would draw the same state twice. A frame that also hashes the whole display (``FULL_EVERY``) is the case that read
twice. GPU-free: the host is a stand-in that counts its reads. Control: the next frame reads again (one read per frame,
not one per mirror)."""
from __future__ import annotations

from types import SimpleNamespace

import numpy

from tools.visualizer_replay import owner_render_parity as parity


class _Host:
    pixels = (8, 6)
    dpr = 1.0

    def __init__(self) -> None:
        self.reads = 0
        self.scene = SimpleNamespace(visualizer_surface=SimpleNamespace(render_identity=None))

    def render(self) -> None:
        pass

    def read(self, *, copy=True):
        self.reads += 1
        rows = numpy.zeros((6, 8, 4), dtype=numpy.uint8)
        rows[..., 0] = self.reads                     # each read a distinct frame
        return rows


def test_a_mirror_frame_reads_the_host_once_and_cuts_its_regions_from_it():
    mirror = parity.SceneMirror()
    host = _Host()
    mirror.host = host
    mirror._region = (1, 1, 4, 3)
    first = mirror.frame(0)                           # FULL_EVERY divides 0: the region and the whole display
    assert "full" in first and host.reads == 1
    assert mirror.frame(1)["hash"] != first["hash"] and host.reads == 2      # control: a new frame reads again
