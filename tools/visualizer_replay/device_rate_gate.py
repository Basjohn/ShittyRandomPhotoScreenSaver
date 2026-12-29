"""The same music from a sound device of another rate: what the Visualizers make of it against the device at 48 kHz.

A recording is brought to the rate and goes in the driver's 10 ms packets through the product's own Windows capture
(``PyAudioWPatchBackend``), behind a stand-in for PortAudio: no device is opened and nothing sounds. What comes out is
analysed for every mode as ``player_sound_gate`` does it for the player's ring, by the same measures, beside the
recording itself. The two are lined up by the filter's delay first, so what is left is the conversion. ``not lined up``
is the recording as a 48 kHz device gives it, about 16 frames earlier in the same blocks; ``another phase`` is the chance
of every start today, half a block. ``--cost`` times one packet instead, on the thread it runs on.

    python tools/visualizer_replay/device_rate_gate.py --out <report.json> [--recording NAME ...]
        [--rates 44100 88200 96000 192000] [--seconds 30] [--modes ...] [--cost]

Exit 1 when a rate is more than a fifth as far away as another phase for any mode.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from tools import artifact_paths  # noqa: E402
from tools.visualizer_replay import player_sound_gate as judge  # noqa: E402
from utils import audio_capture, audio_rate  # noqa: E402

RATE = judge.RATE
RATES = (44100, 88200, 96000, 192000)


class Device:
    """What PortAudio is to the Windows capture. ``deliver`` is its callback; its clock is the sound's own."""

    paFloat32, paContinue, paInputOverflow = 1, 0, 2

    def __init__(self, rate: int, channels: int = 2) -> None:
        self.rate, self.channels, self.now, self.opened = rate, channels, 1000.0, []

    def PyAudio(self):
        return SimpleNamespace(open=self._open, terminate=lambda: None)

    def _open(self, **how):
        self.opened.append(how)
        return SimpleNamespace(start_stream=lambda: None, stop_stream=lambda: None, close=lambda: None)

    def deliver(self, packet: np.ndarray, status: int = 0, late: float = 0.0):
        self.now += len(packet) / self.rate + late
        return self.opened[-1]["stream_callback"](packet.astype(np.float32).tobytes(), len(packet), None, status)


@contextmanager
def capture(device: Device, size: int, hand_on, *, clock: bool = True):
    """The product's Windows capture at ``device``, started. ``clock``: it reads the device's time, not the computer's."""
    backend = audio_capture.PyAudioWPatchBackend(audio_capture.AudioCaptureConfig(block_size=size))
    backend._find_loopback_device = lambda _pa: {"maxInputChannels": device.channels, "defaultSampleRate": device.rate, "index": 1}
    time_of = SimpleNamespace(monotonic=lambda: device.now) if clock else time
    with (mock.patch.dict(sys.modules, pyaudiowpatch=device), mock.patch.object(audio_rate, "time", time_of),
          mock.patch.object(audio_capture.platform, "system", lambda: "Windows")):
        if not backend.start(hand_on):
            raise RuntimeError("the capture did not start")
        try:
            yield backend
        finally:
            backend.stop()


def delay(rate: int) -> float:
    """How late a frame is at 48 kHz, in frames of 48 kHz."""
    return audio_rate.ToAnalysis(rate, RATE).reach * RATE / rate


def heard(turned: np.ndarray, rate: int, size: int) -> list[tuple[int, int, np.ndarray]]:
    """What the analysis takes at every step of the engine: the newest block, as (step, its first frame, block)."""
    device, blocks, found, frame = Device(rate), [], [], 0
    with capture(device, size, blocks.append):
        long, at = rate // 100, 0
        for step in range(1, len(turned) * judge.TICK_HZ // rate):
            while (at + long) * judge.TICK_HZ <= step * rate:
                device.deliver(np.repeat(turned[at:at + long, None], 2, axis=1))
                at += long
            if blocks:
                frame += sum(map(len, blocks))
                found.append((step, frame - len(blocks[-1]), blocks[-1]))
                blocks.clear()
    return found


def later(pcm: np.ndarray, frames: float) -> np.ndarray:
    """A recording that many frames later, also by a part of one, exactly, by its spectrum."""
    spectrum = np.fft.rfft(pcm.astype(np.float64))
    return np.fft.irfft(spectrum * np.exp(-2j * np.pi * np.arange(len(spectrum)) * frames / len(pcm)), len(pcm)).astype(np.float32)


def both_ways(pcm: np.ndarray, rate: int, wanted: tuple[str, ...]) -> dict:
    """One recording from a device at ``rate`` against as it is, for every mode."""
    # Silence at both ends, so that shifting it turns nothing round.
    pcm = np.concatenate([np.zeros(RATE // 10, np.float32), pcm, np.zeros(RATE // 10, np.float32)])
    turned = judge.at_rate(pcm, rate)
    whole = judge._back(turned, rate)
    lined_up = later(whole, delay(rate))
    found, taken = {"exact": False, "looks": {}, "modes": {}}, {}
    for mode in wanted:
        size = judge.block_size(mode)
        blocks = taken.setdefault(size, None) or heard(turned, rate, size)
        taken[size] = blocks = [one for one in blocks if one[1] >= size and one[1] + 2 * size <= len(whole)]

        def of(sound: np.ndarray, off: int = 0):
            return judge._analysis(mode, [(step, sound[first + off:first + off + size]) for step, first, _ in blocks])

        live, system = judge._analysis(mode, [(step, block) for step, _, block in blocks]), of(lined_up)
        found["modes"][mode] = {"ring": judge.apart(system, live), "not lined up": judge.apart(of(whole), live),
                                "another phase": judge.apart(system, of(lined_up, size // 2))}
        found["looks"][size] = {"most apart": round(max(float(np.abs(lined_up[first:first + size] - block).max())
                                                        for _, first, block in blocks), 6)}
    return found


def cost(rate: int, size: int, channels: int = 2, packets: int = 6000) -> dict:
    """Microseconds of one 10 ms packet through the whole callback, handed on to nobody, and of this thread's own time."""
    device = Device(rate, channels)
    packet = np.random.default_rng(1).normal(0, 0.1, (rate // 100, channels)).astype(np.float32).tobytes()
    took = []
    with capture(device, size, lambda _block: None, clock=False):
        call = device.opened[-1]["stream_callback"]
        own = time.thread_time()
        for _ in range(packets):
            began = time.perf_counter()
            call(packet, rate // 100, None, 0)
            took.append((time.perf_counter() - began) * 1e6)
        own = (time.thread_time() - own) / packets * 1e6
    took.sort()
    return {"median us": round(statistics.median(took), 1), "p99 us": round(took[int(packets * 0.99)], 1),
            "own time us": round(own, 1), "of one core %": round(own / 1e4, 3),
            "late ms": 0.0 if rate == RATE else round(delay(rate) / RATE * 1e3, 3)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--recording", nargs="*", help="limit to these recording stems")
    parser.add_argument("--rates", nargs="*", type=int, default=RATES)
    parser.add_argument("--modes", nargs="*", default=judge.modes())
    parser.add_argument("--seconds", type=float, default=30.0)
    parser.add_argument("--cost", action="store_true", help="time a packet instead")
    parser.add_argument("--out", type=artifact_paths.evidence_arg, required=True)
    args = parser.parse_args(argv)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.cost:
        report = {f"{rate} Hz, blocks of {size}, {channels} channels": cost(rate, size, channels)
                  for rate in (RATE, *args.rates) for size in (0, 128, 512) for channels in (2, 8)}
        args.out.write_text(json.dumps(report, indent=1), encoding="utf-8")
        print("\n".join(f"{name}: {row}" for name, row in report.items()), flush=True)
        return 0
    from PySide6.QtCore import QCoreApplication

    app = QCoreApplication.instance() or QCoreApplication([])
    paths = [path for path in sorted(judge.RECORDINGS.glob("*.jsonl")) if not args.recording or path.stem in args.recording]
    if not paths:
        parser.error(f"no such recording in {judge.RECORDINGS}")
    report, said = {"recordings": {}}, []
    for path in paths:
        pcm = judge.sound_of(path)[:round(args.seconds * RATE)]
        row = report["recordings"][path.stem] = {}
        for rate in args.rates:
            row[rate] = both_ways(pcm, rate, tuple(args.modes))
            wrong = judge.problems(row[rate])
            said += [f"{path.stem} at {rate}, {line}" for line in wrong]
            worst = max(one["ring"]["bars"] for one in row[rate]["modes"].values())
            print(f"[DEVICE_RATE] {path.stem} at {rate}: {len(wrong)} problems, bars at most {worst:.4%} apart", flush=True)
            args.out.write_text(json.dumps(report, indent=1), encoding="utf-8")
    app.processEvents()
    report["problems"] = said
    args.out.write_text(json.dumps(report, indent=1), encoding="utf-8")
    print("\n".join(said) or "[DEVICE_RATE] every rate is the same reaction", flush=True)
    return 1 if said else 0


if __name__ == "__main__":
    raise SystemExit(main())
