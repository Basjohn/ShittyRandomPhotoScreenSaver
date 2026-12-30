"""What the native core records in a frame, counted where it records it (``native/core/src/frame_work.h``, ABI 94): no
command of the core goes round the counts, Python's names are the core's, the readings and the trace's totals add up, and a
hidden host's frames are counted and rest. The known numbers of a real program, and one item alone against beside another,
are ``native/core/python/frame_work_check.py``'s."""
from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.performance.frame_trace import FrameTraceEvent
from rendering.native import frame_work as fw

SRC = Path(__file__).resolve().parents[1] / "native" / "core" / "src"
COUNTS = "frame_work.h"

#: Every command that is work for the GPU, as QRhi names it, and Vulkan's own.
_QRHI = ("beginPass", "endPass", "beginComputePass", "endComputePass", "draw", "drawIndexed", "drawIndirect",
         "drawIndexedIndirect", "dispatch", "resourceUpdate", "updateDynamicBuffer", "uploadStaticBuffer", "uploadTexture",
         "copyTexture", "generateMips", "readBackTexture", "readBackBuffer", "beginFullDynamicBufferUpdateForCurrentFrame")
_BARE = re.compile(rf"(?:->|\.)(?:{'|'.join(_QRHI)})\s*\("
                   r"|\bvkCmd(?:Draw|Dispatch|PipelineBarrier|Blit|Copy|Clear|Resolve|Fill|Update|BeginRender)\w*\s*\(")
#: A mesh stage's draw is no command of QRhi's: its own pass's ``draw`` counts it beside Vulkan's command.
_THE_MESH_PASS = ("mode_content.cpp", "form->draw(rhi, cb, ")


def _code(text: str) -> str:
    """Without comments (a string of the core's never holds two slashes before a command's name)."""
    return re.sub(r"//[^\n]*|/\*.*?\*/", "", text, flags=re.S)


def _bare(name: str, text: str) -> list[str]:
    text = _code(text)
    if name == _THE_MESH_PASS[0]:
        text = text.replace(_THE_MESH_PASS[1], "")
    found = []
    for line in text.splitlines():
        if _BARE.search(line) and "vkCmdDrawMeshTasks" not in line:
            found.append(line.strip())
    return found


def _sources() -> dict[str, str]:
    return {path.name: path.read_text(encoding="utf-8") for path in sorted(SRC.iterdir()) if path.suffix in (".cpp", ".h")}


# ------------------------------------------------------------------------------------------- nothing goes round the counts

def test_the_core_records_nothing_that_is_not_counted():
    sources = _sources()
    assert _bare(COUNTS, sources[COUNTS])                       # the control: that file is where the commands are
    assert {name: bare for name, text in sources.items() if name != COUNTS and (bare := _bare(name, text))} == {}


@pytest.mark.parametrize("line", [
    "    cb->draw(3);", "        cb->beginPass(target, colour, { 1.0f, 0 });", "    updates->uploadTexture(t, d);",
    "    m_functions->vkCmdPipelineBarrier(cb, from, to, 0, 0, nullptr, 0, nullptr, 0, nullptr);",
    "    char *at = buffer->beginFullDynamicBufferUpdateForCurrentFrame();", "    cb->dispatch (1, 1, 1);"])
def test_control_one_bare_command_anywhere_is_found(line):
    content = _sources()["mode_content.cpp"]
    assert _bare("mode_content.cpp", f"{content}\n{line}\n") == [line.strip()]
    assert _bare("mode_content.cpp", f"{content}\n// {line}\n") == []


def test_every_count_has_its_name_and_something_that_adds_to_it():
    text = _code(_sources()[COUNTS])
    listed = re.findall(r"^\s*(\w+)(?: = 0)?,?\s*$", text[text.index("enum Count : int {"):text.index("Counts\n")], re.M)
    assert tuple(re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower() for name in listed) == fw.NAMES
    everything = "".join(_code(source) for source in _sources().values())
    assert [name for name in listed if not re.search(rf"countWork\([^;]*FrameWork::{name}\b", everything)] == []


def test_the_frame_edge_is_what_is_counted_and_a_jobs_own_buffer_is_not():
    driver = _code(_sources()["frame_driver.cpp"])
    edge = driver[driver.index("::onBeforeRendering("):]
    edge = edge[:edge.index("\n}\n")]
    assert edge.index("const FrameWorkScope counted(&edgeWork);") < edge.index("recordBackdropPyramids(") \
        < edge.index("m_surfaces->addWork(edgeWork);")
    assert [name for name, text in _sources().items() if "FrameWorkScope" in _code(text)] \
        == ["frame_driver.cpp", "frame_work.cpp", COUNTS]


# ------------------------------------------------------------------------------------------------------------ the readings

def _numbers(**work: int) -> tuple[int, ...]:
    assert set(work) <= set(fw.NAMES)
    return tuple(work.get(name, 0) for name in fw.NAMES)


def test_a_windows_work_is_named_and_two_readings_give_what_lies_between():
    def reading(frames, total):
        one = _numbers(draws=3, render_passes=1)
        return fw.window_work((frames, one, total, [("content", "a mode", frames, one, total)]))

    first, second = reading(4, _numbers(draws=12, render_passes=4)), reading(10, _numbers(draws=30, render_passes=10))
    between = second.since(first)
    assert between.frames == 6 and between.per_frame()["draws"] == 3.0 and between.per_frame()["dispatches"] == 0.0
    share, = second.shares
    assert (share.kind, share.label, share.total) == ("content", "a mode", second.total)
    assert share.since(first.shares[0]) == between
    assert second.since(second).per_frame() == {}                     # nothing recorded between: no figure, never a zero
    with pytest.raises(ValueError):
        fw.window_work((1, (1, 2), _numbers(), []))                   # a core with another list of counts


def test_a_record_of_the_trace_holds_a_day_of_uploads():
    for which in range(len(fw.NAMES)):
        for total in (0, 1, 90 * 86_400 * 32_000_000):                # 90 frames a second of 32 MB, a day long
            packed = fw.packed(which, total)
            assert fw.unpacked(packed) == (which, total) and packed < 2 ** 63


class _Trace:
    """A frame trace that takes what it is given, or refuses it (a full one's answer)."""

    def __init__(self):
        self.records, self.takes = [], True

    def record(self, event, *, screen_index, revision, auxiliary):
        if self.takes:
            self.records.append((event, screen_index, revision, auxiliary))
        return self.takes


def _host(frames: int, **total: int):
    return SimpleNamespace(work_counts=lambda: fw.window_work((frames, _numbers(), _numbers(**total), [])))


def test_the_drain_writes_a_total_when_it_changed_and_again_when_the_trace_refused_it():
    sink = _Trace()
    drain = fw.TraceDrain(sink, screen_index=1)
    drain.drain(_host(1, draws=2, upload_bytes=64))
    named = {fw.NAMES[which]: total for which, total in (fw.unpacked(aux) for *_rest, aux in sink.records)}
    assert named == {"draws": 2, "upload_bytes": 64}
    assert {record[:3] for record in sink.records} == {(FrameTraceEvent.NATIVE_FRAME_WORK, 1, 1)}
    written = len(sink.records)
    drain.drain(_host(1, draws=2, upload_bytes=64))
    assert len(sink.records) == written                               # at rest nothing is written
    sink.takes = False
    drain.drain(_host(2, draws=4, upload_bytes=64))
    sink.takes = True
    drain.drain(_host(3, draws=6, upload_bytes=64))
    assert [fw.unpacked(aux)[1] for *_rest, aux in sink.records[written:]] == [6]       # the total holds the lost frame


def _records(*readings):
    """``(time, screen, frames, {count: total})`` as the drain writes them."""
    return [(time, screen, frames, fw.packed(fw.NAMES.index(name), total))
            for time, screen, frames, totals in readings for name, total in totals.items()]


def test_a_stretch_of_the_trace_gives_its_own_work_a_frame():
    records = _records((10, 0, 1, {"draws": 3}), (15, 0, 2, {"draws": 53, "mip_chains": 1}),     # a warm-up's frame
                       (20, 0, 3, {"draws": 56}), (30, 0, 4, {"draws": 59}), (40, 0, 6, {"draws": 65, "readbacks": 1}),
                       (31, 1, 7, {"draws": 900}), (41, 1, 8, {"draws": 1000}))
    records.sort(key=lambda record: record[0])
    got = fw.work_between(records, 20, 45)
    assert got[0]["frames"] == 4 and set(got[0]["total"]) == set(got[0]["usual"]) == set(fw.NAMES)
    assert {name: value for name, value in got[0]["total"].items() if value} == {"draws": 12, "readbacks": 1}
    # The other screen's first reading stands inside the stretch: what it held before is not this stretch's.
    assert got[1]["frames"] == 1 and got[1]["total"]["draws"] == 100
    assert fw.work_between(records, 12, 45)[0]["total"]["draws"] == 62            # the control: with the warm-up in it
    assert fw.work_between(records, 50, 90) == {}                      # nothing recorded there: no screen, never zeros


def test_a_usual_frame_holds_what_every_frame_does_and_not_what_came_once():
    frames = [(10 * k, 0, k, {"draws": 3 * k + (50 if k > 4 else 0), "mip_chains": int(k > 4)}) for k in range(1, 12)]
    got = fw.work_between(_records(*frames), 15, 200)[0]
    assert got["frames"] == 10 and got["total"]["draws"] == 80 and got["total"]["mip_chains"] == 1
    assert got["usual"]["draws"] == 3 and got["usual"]["mip_chains"] == 0
    # A drain that came once for five frames is five frames of its work, never one of all of it.
    late = fw.work_between(_records(*frames[:5], frames[9], frames[10]), 15, 200)[0]
    assert late["frames"] == 10 and late["total"] == got["total"] and late["usual"]["draws"] == 3


def test_a_window_made_again_counts_from_zero_and_nothing_is_taken_away():
    records = _records((10, 0, 100, {"draws": 300}), (20, 0, 110, {"draws": 330}),
                       (30, 0, 1, {"draws": 3}), (40, 0, 11, {"draws": 33}))
    got = fw.work_between(records, 15, 50)
    assert got[0]["frames"] == 20 and got[0]["total"]["draws"] == 60 and got[0]["usual"]["draws"] == 3


# ------------------------------------------------------------------------------------------------------------ the built core

def test_private_resume_blends_one_frozen_gpu_image_and_releases_it(native_core, qt_app):
    import numpy as np
    from PySide6.QtQuick import QQuickItem
    from rendering.quick.bootstrap import quick_backend_api

    if quick_backend_api() != "vulkan":
        pytest.skip("The frozen composite is a Vulkan operation")
    host = native_core.hidden_host(96, 64)
    root = QQuickItem()
    try:
        host.set_content(root)
        item = native_core.composite(root)

        def pixels(**options):
            item.set(**options)
            return np.frombuffer(host.read().rgba, dtype=np.uint8).astype(int)

        def resources():
            return item.state()["surface"]["live_resources"]

        white = pixels(rect=[0, 0, 96, 64], coverage=None, visible=True, pattern="white")
        steady = resources()
        before = host.work_counts()
        start = pixels(pattern="texel_id", resume_mix=0.0)
        middle = pixels(resume_mix=0.5)
        assert resources() == steady + 1
        end = pixels(resume_mix=1.0)
        assert resources() == steady
        assert host.work_counts().since(before).total["copies"] == 1
        assert np.array_equal(start, white) and np.max(abs(end - white)) > 100
        assert np.max(abs(2 * middle - white - end)) <= 2
        # A second return starts from the new picture. A resize cancels it and cannot capture a partial blend.
        assert np.array_equal(pixels(pattern="white", resume_mix=0.0), end)
        pixels(rect=[0, 0, 48, 32], resume_mix=0.25)
        pixels(resume_mix=0.5)
        assert resources() == steady and host.work_counts().since(before).total["copies"] == 2
        item.destroy()
        host.frames(2)
    finally:
        host.set_content(None)
        host.close()
        root.deleteLater()
        qt_app.processEvents()


def test_a_hidden_hosts_frames_are_counted_and_rest_when_nothing_is_recorded(native_core, qt_app):
    from PySide6.QtQuick import QQuickItem

    host = native_core.hidden_host(96, 64)
    root = QQuickItem()
    try:
        host.set_content(root)
        assert host.work_counts().frames == 0 and host.work_counts().shares == ()
        item = native_core.composite(root)
        item.set(rect=[0, 0, 48, 32], coverage=None, quarters=0, visible=True, pattern="texel_id")
        item.label("a pattern")
        host.frames(3)
        drawn = host.work_counts()
        share, = drawn.shares
        assert drawn.frames >= 1 and drawn.last["render_passes"] == drawn.last["draws"] == 1
        assert share.total == drawn.total and drawn.total["upload_bytes"] > 0
        host.frames(5)
        assert host.work_counts() == drawn                            # nothing changed: nothing was recorded, or counted
        item.set(rect=[0, 0, 64, 32])
        host.frames(3)
        assert host.work_counts().since(drawn).frames >= 1            # the control: a change is recorded and counted
        item.destroy()
        host.frames(2)
        assert host.work_counts().shares == () and host.work_counts().total["draws"] >= drawn.total["draws"]
    finally:
        host.set_content(None)
        host.close()
        root.deleteLater()
        qt_app.processEvents()
