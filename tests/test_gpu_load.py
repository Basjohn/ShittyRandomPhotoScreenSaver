"""The GPU's load at full clock: the number, and the reader over a made-up NVIDIA library."""
from __future__ import annotations

import logging

import pytest

from core.gpu_load import nvml
from core.gpu_load.number import load_at_full_clock
from core.gpu_load.reader import CardMemory, GpuLoadReader

IDLE, POWER_LIMIT, HEAT_LIMIT = 0x1, 0x4, 0x20
#: Readings of an RTX 4090 on 25 and 26 Dec 2026: busy %, clock, the driver's reasons. It names 3135 MHz.
NAMED, FULL = 3135, 2775
RECORDED = ((3, 285, IDLE), (12, 390, IDLE), (15, 2595, IDLE), (24, 870, IDLE), (24, 2595, IDLE), (34, 825, IDLE),
            (44, 840, IDLE), (59, 630, IDLE), (3, 2775, 0), (95, 2775, 0))


def _load(busy, clock, reasons, seen=FULL):
    return load_at_full_clock(busy, clock, NAMED, bool(reasons & IDLE), seen)


# -- the number -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("reasons", (0, POWER_LIMIT, HEAT_LIMIT))
def test_a_card_that_is_busy_all_the_time_and_cannot_clock_higher_reads_full(reasons):
    for clock in (FULL, 2400, 1900):
        assert _load(100, clock, reasons) == _load(100, clock, reasons, None) == 100


def test_the_same_work_reads_the_same_at_every_clock():
    work = 34 * 825                                   # busy time x clock, one of the recorded rows
    loads = [_load(work / clock, clock, IDLE) for clock in (600, 825, 1440, 2595)] + [_load(work / FULL, FULL, 0)]
    assert max(loads) - min(loads) < 0.01             # also over the edge, where the clock is held no longer
    assert loads[0] < work / 600 / 3                  # and not what the busy % says at the idle clock


def test_no_recorded_reading_goes_over_its_busy_time_or_under_nothing():
    for busy, clock, reasons in RECORDED:
        for seen in (None, FULL):
            load = _load(busy, clock, reasons, seen)
            assert 0 <= load <= busy
    ordered = sorted((busy * clock, _load(busy, clock, reasons)) for busy, clock, reasons in RECORDED)
    assert [load for _work, load in ordered] == sorted(load for _work, load in ordered)      # more work, higher figure


@pytest.mark.parametrize("busy, clock, named", ((101, 900, NAMED), (-1, 900, NAMED), (50, 0, NAMED), (50, 900, 0),
                                               (50, 99_999, NAMED), (float("nan"), 900, NAMED)))
def test_numbers_that_cannot_be_a_cards_make_no_load(busy, clock, named):
    assert load_at_full_clock(busy, clock, named, True) is None
    assert load_at_full_clock(busy, clock, named, False) is None


# -- the reader over a made-up library ----------------------------------------------------------------------------------

class _Library:
    """NVML as far as it is called: one entry of ``cards`` a card, ``failing`` the calls that answer with an error."""

    def __init__(self, *cards, failing=()):
        self.cards = [dict(busy=34, clock=825, highest=NAMED, reasons=IDLE, watts=88.5) | card for card in cards or ({},)]
        self.failing, self.inits, self.shutdowns, self.calls = set(failing), 0, 0, []

    def _answer(self, name, device, out, value):
        self.calls.append(name)
        if name in self.failing:
            return 15
        out._obj.value = value
        return 0

    def nvmlInit_v2(self):
        self.inits += 1
        return 9 if "init" in self.failing else 0

    def nvmlShutdown(self):
        self.shutdowns += 1
        return 0

    def nvmlDeviceGetCount_v2(self, count):
        count._obj.value = len(self.cards)
        return 0

    def nvmlDeviceGetHandleByIndex_v2(self, index, handle):
        handle._obj.value = index.value + 1
        return 15 if self.cards[index.value].get("gone") else 0

    def nvmlDeviceGetClockInfo(self, device, _kind, out):
        return self._answer("clock", device, out, self.cards[device.value - 1]["clock"])

    def nvmlDeviceGetMaxClockInfo(self, device, _kind, out):
        return self._answer("highest", device, out, self.cards[device.value - 1]["highest"])

    def nvmlDeviceGetCurrentClocksThrottleReasons(self, device, out):
        return self._answer("reasons", device, out, self.cards[device.value - 1]["reasons"])

    def nvmlDeviceGetPowerUsage(self, device, out):
        return self._answer("watts", device, out, round(self.cards[device.value - 1]["watts"] * 1000))

    def nvmlDeviceGetUtilizationRates(self, device, out):
        self.calls.append("busy")
        if "busy" in self.failing:
            return 15
        out._obj.gpu = self.cards[device.value - 1]["busy"]
        return 0


def _reader(library, memory=None):
    def load(_path):
        if library is None:
            raise OSError("no such library")
        return library

    return GpuLoadReader(lambda: nvml.NvmlGpu(("nvml.dll",), load, log_tag=None),
                         memory=memory or CardMemory())


@pytest.fixture
def lines(caplog):
    caplog.set_level(logging.INFO, logger="core.gpu_load")
    return lambda: [record.getMessage() for record in caplog.records]


def test_a_good_card_gives_load_clock_and_watts_and_says_nothing(lines):
    library = _Library()
    reader = _reader(library)
    readings = [reader.read() for _ in range(3)]
    assert all(reading == readings[0] for reading in readings)
    assert (readings[0].clock_mhz, readings[0].power_w) == (825, 88.5)
    assert readings[0].load_pct == pytest.approx(_load(34, 825, IDLE, None))
    assert library.inits == 1 and library.calls.count("highest") == 1       # what never changes is asked once
    assert lines() == []
    reader.close()
    assert library.shutdowns == 1 and reader.read() is None


def test_once_the_card_showed_its_full_clock_the_same_load_reads_alike_on_both_sides_of_the_edge():
    memory = CardMemory()
    library = _Library(dict(busy=100, clock=FULL, reasons=0))
    reader = _reader(library, memory)
    assert [reader.read().load_pct for _ in range(2)] == [100, 100]
    library.cards[0].update(busy=60, clock=2595, reasons=IDLE)
    held = _reader(library, memory).read().load_pct               # another reader: the figure left the screen and is back
    library.cards[0].update(busy=round(60 * 2595 / FULL), clock=FULL, reasons=0)
    assert abs(_reader(library, memory).read().load_pct - held) < 1


def test_a_clock_under_a_power_or_heat_limit_is_not_taken_for_the_cards_full_clock():
    library = _Library(dict(busy=100, clock=1900, reasons=POWER_LIMIT))
    reader = _reader(library)
    assert [reader.read().load_pct for _ in range(3)] == [100] * 3
    library.cards[0].update(busy=50, clock=1900, reasons=IDLE)
    assert reader.read().load_pct == pytest.approx(_load(50, 1900, IDLE, None))


@pytest.mark.parametrize("rising", ((600, 600, 600), (2100,), (600, 2100)))
def test_a_clock_caught_while_the_card_speeds_up_is_no_measure(rising):
    library = _Library()
    reader = _reader(library)
    for clock in rising:
        library.cards[0].update(busy=20, clock=clock, reasons=0)
        assert reader.read() is not None
    library.cards[0].update(busy=40, clock=600, reasons=IDLE)
    assert reader.read().load_pct == pytest.approx(_load(40, 600, IDLE, None))


def test_a_measure_that_was_too_low_gives_way_to_the_first_faster_clock(lines):
    library = _Library()
    reader = _reader(library)
    for clock, reasons in ((2100, 0), (2100, 0), (2595, IDLE)):
        library.cards[0].update(busy=40, clock=clock, reasons=reasons)
        assert reader.read() is not None and lines() == []        # no nonsense: the row stays
    library.cards[0].update(busy=40, clock=600, reasons=IDLE)
    assert reader.read().load_pct == pytest.approx(_load(40, 600, IDLE, 2595))


@pytest.mark.parametrize("silent", ("gone", "clock"))
def test_a_cards_full_clock_stays_its_own_when_another_card_falls_silent(silent):
    memory = CardMemory()
    small, large = dict(busy=5, clock=1700, highest=1800, reasons=0), dict(busy=100, clock=FULL, reasons=0)
    library = _Library(small, large)
    reader = _reader(library, memory)
    assert [reader.read().load_pct for _ in range(2)] == [100, 100]
    library.cards[0].update({"gone": True} if silent == "gone" else {"clock": 0})
    library.cards[1].update(busy=60, clock=1500, reasons=IDLE)
    assert _reader(library, memory).read().load_pct == pytest.approx(_load(60, 1500, IDLE, FULL))


def test_a_driver_no_card_answers_is_remembered_until_one_does(monkeypatch):
    from core import gpu_load

    memory = CardMemory()
    monkeypatch.setattr(gpu_load, "process_memory", memory)
    monkeypatch.setattr(gpu_load, "_installed", lambda: True)
    library = _Library(failing={"clock"})
    reader = _reader(library, memory)
    assert reader.read() is None and not reader.ended and gpu_load.driver_present()      # one fresh start is owed
    assert reader.read() is None and reader.ended and not gpu_load.driver_present()
    library.failing = set()
    assert _reader(library, memory).read() is not None and gpu_load.driver_present()


def test_with_two_cards_the_one_that_works_harder_is_shown():
    # The first is busy longer and does less: at an idle clock.
    reading = _reader(_Library(dict(busy=40, clock=300), dict(busy=30, clock=2400, watts=210.0))).read()
    assert (reading.clock_mhz, reading.power_w) == (2400, 210.0)


def test_watts_may_be_missing_and_never_stand_at_nonsense():
    assert _reader(_Library(failing={"watts"})).read().power_w is None
    for watts in (0.0, 4_000_000.0):
        reading = _reader(_Library(dict(watts=watts))).read()
        assert reading is not None and reading.power_w is None


@pytest.mark.parametrize("library, reason", (
    (None, "no_nvml_library"), (_Library(failing={"init"}), "nvmlInit_9"), (_Library(), None)))
def test_without_a_card_to_read_there_is_no_figure_one_line_and_no_second_try(lines, library, reason):
    if reason is None:
        library.cards, reason = [], "no_devices_0"
    reader = _reader(library)
    assert [reader.read() for _ in range(4)] == [None] * 4
    assert len(lines()) == 1 and reason in lines()[0]
    assert library is None or library.inits == 1


@pytest.mark.parametrize("call", ("busy", "clock", "highest", "reasons"))
def test_half_a_reading_is_none_at_all(lines, call):
    library = _Library(failing={call})
    reader = _reader(library)
    assert [reader.read() for _ in range(5)] == [None] * 5
    assert library.inits == library.shutdowns == 2          # one fresh start, then the driver is left alone
    assert sum("no figure is shown" in line for line in lines()) == 1


@pytest.mark.parametrize("card", (dict(busy=250), dict(clock=0), dict(clock=70_000), dict(highest=0)))
def test_nonsense_numbers_make_no_figure(lines, card):
    reader = _reader(_Library(card))
    assert [reader.read() for _ in range(3)] == [None] * 3
    assert "nonsense" in lines()[-1]


def test_a_driver_that_was_reset_is_started_afresh_and_one_that_fails_for_good_is_left(lines):
    library = _Library()
    reader = _reader(library)
    assert reader.read() is not None
    library.failing = {"clock"}
    assert reader.read() is None
    library.failing = set()
    assert reader.read() is not None and library.inits == 2
    library.failing = {"clock"}
    assert reader.read() is None
    library.failing = set()
    calls = len(library.calls)
    assert [reader.read() for _ in range(3)] == [None] * 3 and len(library.calls) == calls
    assert library.inits == library.shutdowns == 2
    assert sum("no figure is shown" in line for line in lines()) == 1


def test_a_library_that_lacks_a_call_is_a_failure_and_no_crash():
    class Old(_Library):
        nvmlDeviceGetCurrentClocksThrottleReasons = None

    assert _reader(Old()).read() is None


def test_the_library_is_only_ever_loaded_from_its_own_folder():
    import os

    if os.name == "nt":
        assert all(os.path.isabs(path) for path in nvml.default_library_paths())
