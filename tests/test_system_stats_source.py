"""Focused, hardware-free System Stats S0 source contracts."""
from __future__ import annotations

from itertools import count
from types import SimpleNamespace

from core.system_stats.source import (
    PersistentWindowsGpuAdapterSource,
    WholeSystemCpuRamSource,
    adapter_identity_from_instance,
)


class _Times(tuple):
    def __new__(cls, user: float, system: float, idle: float):
        value = super().__new__(cls, (user, system, idle))
        value.idle = idle
        return value


def _pulse():
    """A clock that goes on by the card's ten seconds at every look."""
    return map(float, count(0, 10)).__next__


def test_cpu_ram_first_cpu_observation_is_warming_then_uses_own_delta():
    times = iter((_Times(10, 20, 70), _Times(13, 22, 75)))
    source = WholeSystemCpuRamSource(
        cpu_times=lambda: next(times),
        virtual_memory=lambda: SimpleNamespace(total=1000, used=400),
        monotonic=_pulse(),
    )
    first = source.sample()
    second = source.sample()
    assert first.cpu_status == "warming"
    assert first.cpu_pct is None
    assert first.ram_status == "ok"
    assert (first.ram_used_bytes, first.ram_total_bytes) == (400, 1000)
    assert second.cpu_status == "ok"
    assert second.cpu_pct == 50.0


def test_cpu_source_rejects_reset_negative_and_zero_deltas():
    times = iter((_Times(10, 20, 70), _Times(9, 20, 71), _Times(9, 20, 71)))
    source = WholeSystemCpuRamSource(
        cpu_times=lambda: next(times),
        virtual_memory=lambda: SimpleNamespace(total=1, used=0),
        monotonic=_pulse(),
    )
    assert source.sample().cpu_status == "warming"
    assert source.sample().cpu_status == "invalid_delta"
    assert source.sample().cpu_status == "invalid_delta"


def test_ram_source_rejects_invalid_snapshot():
    source = WholeSystemCpuRamSource(
        cpu_times=lambda: _Times(1, 1, 1),
        virtual_memory=lambda: SimpleNamespace(total=100, used=101),
    )
    sample = source.sample()
    assert sample.ram_status == "invalid"
    assert sample.ram_used_bytes is None


class _Net:
    def __init__(self, received: int, sent: int) -> None:
        self.bytes_recv = received
        self.bytes_sent = sent


def test_uptime_and_network_share_the_existing_source_pulse_without_extra_owner():
    nets = iter((_Net(1_000, 500), _Net(21_480, 10_740)))
    times = iter((100.0, 110.0))
    wall = iter((1_100.0, 1_110.0))
    source = WholeSystemCpuRamSource(
        cpu_times=lambda: _Times(1, 1, 8),
        virtual_memory=lambda: SimpleNamespace(total=1_000, used=400),
        net_io_counters=lambda: next(nets),
        boot_time=lambda: 1_000.0,
        wall_time=lambda: next(wall),
        monotonic=lambda: next(times),
    )
    first = source.sample()
    second = source.sample()

    assert first.uptime_status == "ok"
    assert first.uptime_seconds == 100.0
    assert first.network_status == "warming"
    assert first.network_rx_bps is None and first.network_tx_bps is None
    assert second.uptime_seconds == 110.0
    assert second.network_status == "ok"
    assert second.network_rx_bps == 2048.0
    assert second.network_tx_bps == 1024.0


def test_a_sample_right_after_another_keeps_the_rates_and_what_they_are_reckoned_from():
    """The card begins to show at any moment, and everything is sampled then."""
    # 100 units of CPU time and 1,000 bytes a second; half of the CPU time is idle.
    now = [0.0]
    source = WholeSystemCpuRamSource(
        cpu_times=lambda: _Times(50 * now[0], 0, 50 * now[0] if now[0] != 1.002 else 40),
        net_io_counters=lambda: _Net(int(1000 * now[0]), int(500 * now[0])),
        monotonic=lambda: now[0])

    def rates_at(moment):
        now[0] = moment
        sample = source.sample()
        return sample.cpu_status, sample.cpu_pct, sample.network_status, sample.network_rx_bps

    warming = ("warming", None, "warming", None)
    assert [rates_at(moment) for moment in (0.0, 0.003, 0.4)] == [warming] * 3
    good = ("ok", 50.0, "ok", 1000.0)
    assert [rates_at(moment) for moment in (1.0, 1.002, 1.3, 11.0)] == [good] * 4


def test_disabled_system_stats_metrics_are_not_sampled_on_shared_pulse():
    calls = {"cpu": 0, "memory": 0, "network": 0, "boot": 0, "wall": 0}

    def cpu_times():
        calls["cpu"] += 1
        return _Times(1, 1, 8)

    def memory():
        calls["memory"] += 1
        return SimpleNamespace(total=1000, used=400)

    def network():
        calls["network"] += 1
        return _Net(100, 50)

    def boot():
        calls["boot"] += 1
        return 1000.0

    def wall():
        calls["wall"] += 1
        return 1100.0

    source = WholeSystemCpuRamSource(
        cpu_times=cpu_times,
        virtual_memory=memory,
        net_io_counters=network,
        boot_time=boot,
        wall_time=wall,
        sample_cpu=False,
        sample_memory=True,
        sample_uptime=False,
        sample_network=False,
    )
    sample = source.sample()

    assert sample.cpu_status == "disabled"
    assert sample.ram_status == "ok"
    assert sample.uptime_status == "disabled"
    assert sample.network_status == "disabled"
    assert calls == {"cpu": 0, "memory": 1, "network": 0, "boot": 0, "wall": 0}


class _Pdh:
    def __init__(self, *, available: bool = True) -> None:
        self.available = available
        self.closed: list[object] = []
        self.collected = 0
        self.query = object()
        self.engine_instances = (
            "luid_0x00000000_0x00000001_phys_0_eng_3D",
            "luid_0x00000000_0x00000001_phys_0_eng_copy",
            "luid_0x00000000_0x00000002_phys_0_eng_3D",
        )
        self.memory_instances = (
            "luid_0x00000000_0x00000001_phys_0",
            "luid_0x00000000_0x00000002_phys_0",
        )
        self.values = {
            ("GPU Engine", self.engine_instances[0], "Utilization Percentage"): 40.0,
            ("GPU Engine", self.engine_instances[1], "Utilization Percentage"): 60.0,
            ("GPU Engine", self.engine_instances[2], "Utilization Percentage"): 25.0,
            ("GPU Adapter Memory", self.memory_instances[0], "Dedicated Usage"): 400,
            ("GPU Adapter Memory", self.memory_instances[0], "Dedicated Limit"): 1000,
            ("GPU Adapter Memory", self.memory_instances[1], "Dedicated Usage"): 200,
            ("GPU Adapter Memory", self.memory_instances[1], "Dedicated Limit"): 500,
        }

    def is_available(self): return self.available
    def open_query(self): return self.query
    def close_query(self, query): self.closed.append(query)
    def enumerate_instances(self, object_name):
        return self.engine_instances if object_name == "GPU Engine" else self.memory_instances
    def add_counter(self, _query, object_name, instance, counter_name): return (object_name, instance, counter_name)
    def collect(self, _query): self.collected += 1
    def read_double(self, counter): return self.values[counter]
    def read_large(self, counter): return self.values[counter]


def test_pdh_source_groups_only_same_adapter_and_uses_max_engine_not_sum():
    pdh = _Pdh()
    source = PersistentWindowsGpuAdapterSource(pdh)
    assert source.sample().status == "warming"
    sample = source.sample()
    assert sample.status == "ok"
    assert [(row.adapter_identity, row.gpu_pct, row.vram_used_bytes, row.vram_total_bytes) for row in sample.adapters] == [
        ("luid_0x00000000_0x00000001", 60.0, 400, 1000),
        ("luid_0x00000000_0x00000002", 25.0, 200, 500),
    ]
    assert sample.engine_counter_count == 3
    assert sample.memory_counter_count == 4
    source.close()
    assert pdh.closed == [pdh.query]
    assert source.cardinality() == {"query_open": False, "engine_counters": 0, "memory_counters": 0, "adapter_identities": 0}


def test_pdh_source_is_explicitly_unsupported_without_backend():
    source = PersistentWindowsGpuAdapterSource(_Pdh(available=False))
    sample = source.sample()
    assert sample.status == "unsupported"
    assert sample.adapters == ()
    assert sample.query_open is False


def test_pdh_query_failure_is_terminal_not_recurring_rediscovery():
    class _BrokenPdh(_Pdh):
        def enumerate_instances(self, _object_name):
            raise RuntimeError("PDH unavailable")

    pdh = _BrokenPdh()
    source = PersistentWindowsGpuAdapterSource(pdh)
    assert source.sample().status == "query_error"
    assert source.sample().status == "query_error"
    assert pdh.closed == [pdh.query]


def test_adapter_identity_requires_luid_not_process_or_arbitrary_instance():
    assert adapter_identity_from_instance("pid_1234_luid_0x00000000_0x00000001_phys_0") == "luid_0x00000000_0x00000001"
    assert adapter_identity_from_instance("pid_1234_eng_3d") is None


class _GpuReader:
    """``None``: a reading that failed; ``ENDED``: the one after which none comes."""

    def __init__(self, readings) -> None:
        self.readings, self.closed, self.ended = iter(readings), 0, False

    def read(self):
        reading = next(self.readings)
        self.ended = reading is ENDED
        return None if self.ended else reading

    def close(self) -> None:
        self.closed += 1


ENDED = object()


def _gpu_source(readings, **selection):
    made = []
    source = WholeSystemCpuRamSource(sample_cpu=False, sample_memory=False, sample_uptime=False, sample_network=False,
                                     gpu_reader=lambda: made.append(_GpuReader(readings)) or made[-1], **selection)
    return source, made


def test_the_gpu_is_opened_by_the_first_sample_after_its_card_shows():
    reading = SimpleNamespace(load_pct=22.5, clock_mhz=1935, power_w=None)
    source, made = _gpu_source([reading, None, reading, ENDED], sample_gpu=True)
    assert source.sample().gpu_status == "warming" and made == [] and not source.holds_gpu()
    assert source.admit_gpu() is True and source.admit_gpu() is False and made == []
    sample = source.sample()
    assert (sample.gpu_status, sample.gpu_load_pct, sample.gpu_clock_mhz, sample.gpu_power_w) == ("ok", 22.5, 1935, None)
    assert source.sample().gpu_status == "warming"          # one that failed may be made up for: the row stays
    assert source.sample().gpu_status == "ok"
    failed = source.sample()
    assert (failed.gpu_status, failed.gpu_load_pct, failed.gpu_clock_mhz) == ("unavailable", None, None)
    assert len(made) == 1 and source.holds_gpu()
    source.close()
    assert made[0].closed == 1 and not source.holds_gpu()
    assert source.sample().gpu_status == "warming" and len(made) == 1       # a sample still under way opens nothing


def test_a_library_that_may_be_opened_at_any_moment_is_already_a_workers_to_give_back():
    """The memory is read before the GPU: a card that goes at that moment must not wait on the GUI thread."""
    held = []
    source = WholeSystemCpuRamSource(
        sample_cpu=False, sample_uptime=False, sample_network=False, sample_gpu=True, gpu_reader=lambda: _GpuReader([None]),
        virtual_memory=lambda: held.append(source.holds_gpu()) or SimpleNamespace(total=2, used=1))
    source.sample()
    source.admit_gpu()
    source.sample()
    assert held == [False, True]


def test_a_card_that_does_not_show_the_gpu_never_makes_a_reader():
    source, made = _gpu_source([], sample_gpu=False)
    assert source.admit_gpu() is False
    assert source.sample().gpu_status == "disabled" and made == []
