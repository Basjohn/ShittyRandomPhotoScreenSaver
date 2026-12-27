"""A photo given to the core is read where it is (ABI 98): the core holds a reference to the bytes instead of a copy of
33 MB a use at 4K, and gives it back once its upload has read them."""
from __future__ import annotations

import gc
import sys

import pytest

from tests._native_module import BUILT, NOT_BUILT

pytestmark = pytest.mark.skipif(not BUILT, reason=NOT_BUILT)

#: 921,600 bytes a photo: past the size below which the core copies.
WIDTH, HEIGHT = 640, 360


@pytest.fixture
def taker():
    from tools.native_transition_capture import NativeTransitionCapture

    capture = NativeTransitionCapture(WIDTH, HEIGHT)
    yield capture
    capture.close()


def _settle(taker):
    """Until every reference the core let go of on another thread is back: the application's own turns."""
    taker.core.wait_jobs_idle(20000)
    for _ in range(4):
        taker._frames(1)
    gc.collect()


def test_a_photo_and_a_field_that_reads_it_hold_the_same_bytes_and_give_them_back(taker, monkeypatch):
    from rendering.native.mode import NativeMode

    held: list = []

    def counted(name, find):
        plain = getattr(NativeMode, name)

        def call(self, *args, **kwargs):
            pixels = find(args, kwargs)
            before = sys.getrefcount(pixels)
            plain(self, *args, **kwargs)
            held.append((name, id(pixels), len(pixels or b""), sys.getrefcount(pixels) - before))

        monkeypatch.setattr(NativeMode, name, call)

    counted("texture", lambda args, _kwargs: args[1])
    counted("field", lambda _args, kwargs: kwargs.get("pixels"))
    run = taker.production_run("edge_bloom")
    photos = {id(image.rgba8): image.rgba8 for image in (run.request.source_image, run.request.destination_image)}
    before = {key: sys.getrefcount(pixels) for key, pixels in photos.items()}
    image, _ms = taker.render(run, 0.5)
    assert len(set(image.getdata())) > 16                              # a picture was drawn from them

    lent = [entry for entry in held if entry[1] in photos]
    assert {entry[1] for entry in lent} == set(photos)                 # Python hands over the photo itself
    assert {entry[0] for entry in lent} == {"texture", "field"}
    assert all(more == 1 for _name, _key, _size, more in lent)         # held, once a use, and no copy made of it
    taker.layer.transition(None)
    taker._run = None
    _settle(taker)
    assert {key: sys.getrefcount(pixels) for key, pixels in photos.items()} == before


def test_a_small_image_is_copied_and_never_held(taker):
    taker._start(taker.production_run("crossfade"))
    pixels = bytes(range(256)) * 16
    before = sys.getrefcount(pixels)
    taker.layer.mode.texture("small", pixels, (32, 32))
    assert sys.getrefcount(pixels) == before


def test_bytes_lent_to_an_upload_that_never_runs_come_back(taker):
    """Replaced before any frame read them, as a skipped photo is."""
    taker._start(taker.production_run("crossfade"))
    first, second = (bytes([shade]) * (WIDTH * HEIGHT * 4) for shade in (40, 90))
    before = [sys.getrefcount(first), sys.getrefcount(second)]
    taker.layer.mode.texture("skipped", first, (WIDTH, HEIGHT))
    assert sys.getrefcount(first) == before[0] + 1
    taker.layer.mode.texture("skipped", second, (WIDTH, HEIGHT))
    taker.layer.mode.remove_texture("skipped")
    _settle(taker)
    assert [sys.getrefcount(first), sys.getrefcount(second)] == before
