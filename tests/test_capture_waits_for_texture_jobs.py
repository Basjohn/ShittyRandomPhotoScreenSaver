"""A capture's draw counts only once the content's texture upload jobs have committed (``DrawWatch(settled=True)``):
on Vulkan a texture the frame sends uploads on the core's job queue while the record draws with the front it holds, so
a capture read at the first draw showed Extruded Spectrum's Mirror Faces over the placeholder (20 Dec). A live view's
watch does not wait. The end-to-end check is ``test_extruded_spectrum_studio``'s production-renderer test."""
from __future__ import annotations

from types import SimpleNamespace

from rendering.quick.visualizer.native_capture import DrawWatch


class _Composite:
    def __init__(self) -> None:
        self.draws, self.accepted, self.pending = 0, 0, 0

    def content_status(self):
        return SimpleNamespace(draws=self.draws)

    def state(self):
        return {"mode": {"accepted": self.accepted, "admission_rejected": 0,
                         "texture_jobs": {"pending": self.pending}}}


def _drawn_over_an_upload(watch: DrawWatch) -> list[bool]:
    composite = _Composite()
    route = SimpleNamespace(trace_composite=composite)
    watch.arm(route)
    composite.accepted, composite.draws, composite.pending = 1, 1, 1     # drawn while the wallpaper uploads
    answers = [watch.drew(route)]
    composite.pending, composite.draws = 0, 2                             # committed; the next record draws it
    answers.append(watch.drew(route))
    return answers


def test_a_capture_counts_the_draw_after_the_upload_commits():
    assert _drawn_over_an_upload(DrawWatch(settled=True)) == [False, True]


def test_a_live_view_counts_the_first_draw():
    assert _drawn_over_an_upload(DrawWatch()) == [True, False]           # control: the first draw counts, as before

