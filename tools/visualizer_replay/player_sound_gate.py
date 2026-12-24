"""The same music through both ways: what the Visualizers make of it as the system's sound, and out of the player's ring.

The player's engine plays a recording into memory (no device, no sound), and the product's own source for the ring
(``smp/audio/visualizer_sound.py``) hands its blocks to the analysis of every mode. Beside it the same analysis gets the
same blocks straight from the recording, as a sound device would have delivered them. Reported by recording, rate and
mode: how far everything that a mode reads is apart (the sum of the differences over the sum of the values), the onsets
that only one of them has, how far the analysis is from the ear, and what one look costs. The measure for all of it is
the row ``another phase``: the recording against itself, its blocks begun half a block later, which is the chance of
every start today. ``--worker``: a real engine worker process hears the ring while the song plays by the computer's
clock, and then stands.

    python tools/visualizer_replay/player_sound_gate.py --smp --out <report.json> [--recording NAME ...]
        [--rates 48000 44100 96000] [--seconds 30] [--modes ...] [--loudness LUFS] [--worker]

``--loudness``: the song is mastered so many LUFS loud, and the player is told so, as after its one pass over the song.
What every mode makes of it must be what it makes of the recording, which has the level of a song at -18.

Exit 1 when the blocks at 48 kHz are not the recording's own, bit for bit, another rate or loudness is more than a fifth
as far away as another phase for any mode, or the worker shows no bars.
"""
from __future__ import annotations

import argparse
import json
import math
import mmap
import os
import statistics
import struct
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from smp.audio import loader, ring, ring_layout as layout, visualizer_sound  # noqa: E402
from tools import artifact_paths  # noqa: E402
from utils.audio_capture import AudioCaptureConfig  # noqa: E402

RECORDINGS = ROOT / "logs" / "visualizer_recordings"
RATE = visualizer_sound.RATE
TICK_HZ = 90
#: The song begins a little later than its stream, whose first moments fade in for the ear.
QUIET_S = 0.5
#: How loud a song is in the ring if anybody knows its loudness.
RING_LUFS = -18.0


def modes() -> tuple[str, ...]:
    from core.settings.visualizer_mode_registry import iter_all_visualizer_mode_descriptors

    return tuple(descriptor.mode_id for descriptor in iter_all_visualizer_mode_descriptors())


def at_rate(pcm: np.ndarray, rate: int) -> np.ndarray:
    """All of a recording at another rate, exactly, by its spectrum."""
    common = math.gcd(RATE, rate)
    up, down = rate // common, RATE // common
    pcm = pcm[:len(pcm) // down * down].astype(np.float64)
    spectrum = np.fft.rfft(pcm)
    size = len(pcm) // down * up
    turned = np.zeros(size // 2 + 1, dtype=complex)
    keep = min(len(spectrum), len(turned))
    turned[:keep] = spectrum[:keep]
    return (np.fft.irfft(turned, size) * (up / down)).astype(np.float32)


def write_song(path: Path, mono: np.ndarray, rate: int) -> Path:
    """A song that the ring has at the level of ``mono`` over ``LEVEL``, on both sides, as 32 bit floats."""
    mono = np.concatenate([np.zeros(round(QUIET_S * rate), np.float32), mono / np.float32(visualizer_sound.LEVEL)])
    sound = np.repeat(mono[:, None], 2, axis=1).astype("<f4").tobytes()
    form = struct.pack("<HHIIHH", 3, 2, rate, rate * 8, 8, 32)
    head = b"WAVEfmt " + struct.pack("<I", len(form)) + form + b"data" + struct.pack("<I", len(sound))
    path.write_bytes(b"RIFF" + struct.pack("<I", len(head) + len(sound)) + head + sound)
    return path


class Player:
    """The player's engine in memory, playing one song. Its time is what was played, from nought on."""

    def __init__(self, song: Path, rate: int, loudness: float | None = None) -> None:
        self.rate, self._moved, self._number = rate, 0, 0
        self.engine = loader.load().module.Engine()
        self.command("ring", on=True)
        self.command("track", track=1, path=str(song), measured=None if loudness is None else {"loudness": loudness})
        self.command("play")
        self.until(0.05)
        self.ring = self.engine.state()["ring"]
        if not self.ring:
            raise RuntimeError(f"the engine does not play {song.name}: {self.engine.state()}")

    def command(self, kind: str, **values) -> None:
        self._number += 1
        self.engine.command(self._number, kind, **values)

    def until(self, seconds: float) -> None:
        frames = round(seconds * self.rate) - self._moved
        if frames > 0:
            self.engine.advance(frames)
            self._moved += frames

    def now(self) -> int:
        return self._moved * 1_000_000_000 // self.rate

    def close(self) -> None:
        self.engine.close()


@contextmanager
def _clock(now):
    """The source's clock is the player's, which in memory is not the computer's."""
    kept, visualizer_sound.time = visualizer_sound.time, SimpleNamespace(perf_counter_ns=now)
    try:
        yield
    finally:
        visualizer_sound.time = kept


def heard(song: Path, rate: int, size: int, seconds: float, loudness: float | None = None) -> dict:
    """What the analysis would take at every step: the newest block and its first frame, counted from the song's begin at
    48 kHz, as (step, frame, block). And how far behind the ear its end was, in ms, and the milliseconds of every look."""
    player, blocks, taken, late, cost = Player(song, rate, loudness), [], [], [], []
    source = visualizer_sound.player_sound(player.ring).open(AudioCaptureConfig(block_size=size))
    begin = round(QUIET_S * RATE)
    try:
        with _clock(player.now):
            if not source.start(taken.append):
                raise RuntimeError("the ring cannot be read")
            for step in range(1, round(seconds * TICK_HZ)):
                player.until(0.05 + step / TICK_HZ)
                began = time.perf_counter()
                source.pull()
                cost.append((time.perf_counter() - began) * 1e3)
                if not taken:
                    continue
                first = (source._next - 1) * source._negotiated_block_size
                late.append((player.now() * RATE / 1e9 - first - len(taken[-1])) / RATE * 1e3)
                blocks.append((step, first - begin, taken[-1]))
                taken.clear()
    finally:
        source.stop()
        player.close()
    return {"blocks": blocks, "late": late, "cost": cost}


def readings(engine) -> dict:
    """Everything of the analysis that a mode can read, beside the bars."""
    from widgets.spotify_visualizer.beat_engine import _SpotifyBeatEngine as Engine

    def four(bands) -> tuple:
        return bands.bass, bands.mid, bands.high, bands.overall

    transient = Engine.get_transient_energy_bands(engine)
    spectrum = engine._audio_worker._freq_values
    return {
        "bands": four(Engine.get_pre_agc_energy_bands(engine)),
        "live bands": four(Engine.get_live_pre_agc_energy_bands(engine)),
        "bubble bands": four(Engine.get_bubble_energy_bands(engine)),
        "extruded bubble body": four(Engine.get_extruded_bubble_body_bands(engine)),
        "ribbon body": four(Engine.get_waveform_ribbon_body_bands(engine)),
        "transients": (transient.bass_transient, transient.mid_transient, transient.high_transient),
        "level": tuple(Engine.get_musical_level(engine)),
        "intensity": (Engine.get_musical_intensity(engine),),
        "spectrum": () if spectrum is None else tuple(spectrum),
    }


def block_size(mode: str) -> int:
    """The mode's own block, as its default settings ask for it."""
    return _analysis(mode, ())[2]


def _analysis(mode: str, blocks) -> tuple[list[dict], list[tuple], int]:
    """The production analysis as ``mode`` configures it, over (step, block): the readings, and the onsets as (step, kind)."""
    from tools.freeze_visualizer_settings import load_frozen
    from widgets.spotify_visualizer.bar_computation import compute_bars_from_samples
    from widgets.spotify_visualizer.beat_engine import _SpotifyBeatEngine as Engine
    from widgets.spotify_visualizer.feature_replay import ReplayBeatEngine, configure_offline_controller, deterministic_clock
    from widgets.spotify_visualizer.runtime_controller import VisualizerRuntimeController

    series, onsets, last = [], [], None
    with deterministic_clock() as clock:
        engine = ReplayBeatEngine(32)
        controller = VisualizerRuntimeController(runtime_generation=0, initial_mode=mode, engine_factory=lambda _count: engine)
        controller.engine = engine
        configure_offline_controller(controller, mode, 0, None, dict(load_frozen(mode)))
        worker = engine._audio_worker
        state = worker.make_compute_snapshot()
        state._np = np
        for step, block in blocks:
            clock[0] = 10.0 + step / TICK_HZ
            bars = compute_bars_from_samples(state, block)
            worker.commit_compute_snapshot(state)
            series.append({"bars": tuple(bars), **readings(engine)})
            for event in Engine.get_onset_events(engine, 0):
                if last is None or event.serial > last:
                    last = event.serial
                    onsets.append((step, event.kind))
        controller.close_render_admission()
    return series, onsets, int(worker._preferred_block_size or 0) or RATE // 100


def apart(one, other) -> dict:
    """How far two analyses are apart, by what is read of them, and the onsets that only one of them has."""
    found = {}
    for name in one[0][0]:
        width = max(len(step[name]) for step in (*one[0], *other[0]))
        a, b = (np.array([step[name] or (0.0,) * width for step in steps], dtype=np.float64) for steps in (one[0], other[0]))
        whole = (np.abs(a).sum() + np.abs(b).sum()) / 2
        found[name] = round(float(np.abs(a - b).sum() / whole), 6) if whole > 1e-9 else 0.0
    left, missing = list(other[1]), 0
    for step, kind in one[1]:
        near = next((onset for onset in left if onset[1] == kind and abs(onset[0] - step) <= 2), None)
        if near is None:
            missing += 1
        else:
            left.remove(near)
    found["onsets"] = {"all": len(one[1]), "missing": missing, "new": len(left)}
    return found


def both_ways(pcm: np.ndarray, rate: int, wanted: tuple[str, ...], seconds: float, folder: Path, loudness: float | None = None,
              told: bool = True) -> dict:
    """One recording at one rate, out of the ring against as it is, for every mode. ``loudness``: how loud the song is
    mastered, in LUFS, and ``told``: whether the player knows it."""
    turned = pcm if rate == RATE else at_rate(pcm, rate)
    # What the way to another rate and back leaves of the recording: nobody hears more of it at that rate.
    whole = pcm if rate == RATE else _back(turned, rate)
    louder = 1.0 if loudness is None else 10 ** ((loudness - RING_LUFS) / 20)
    song = write_song(folder / f"{uuid.uuid4().hex}.wav", turned if louder == 1.0 else turned * louder, rate)
    # The recording as the song's own numbers give it: dividing and multiplying by LEVEL rounds the last bit.
    level = np.float32(visualizer_sound.LEVEL)
    whole = np.concatenate([np.zeros(RATE, np.float32), (whole / level).astype(np.float32) * level, np.zeros(RATE, np.float32)])
    found, looks = {"exact": rate == RATE and louder == 1.0, "modes": {}, "looks": {}}, {}
    try:
        for mode in wanted:
            size = block_size(mode)
            if size not in looks:
                looks[size] = look = heard(song, rate, size, seconds, loudness if told else None)
                direct = [whole[RATE + first:RATE + first + size] for _, first, _ in look["blocks"]]
                error = max(float(np.abs(a - b).max()) for a, (_, _, b) in zip(direct, look["blocks"]))
                late, cost = look["late"], look["cost"]
                found["looks"][size] = {
                    "same": all(np.array_equal(a, b) for a, (_, _, b) in zip(direct, look["blocks"])),
                    "most apart": round(error, 9), "ms behind the ear": [round(min(late), 2), round(max(late), 2)],
                    "ms a look": [round(statistics.fmean(cost), 4), round(sorted(cost)[int(len(cost) * 0.99)], 4)]}
            blocks = looks[size]["blocks"]
            system = _analysis(mode, [(step, whole[RATE + first:RATE + first + size]) for step, first, _ in blocks])
            phase = _analysis(mode, [(step, whole[RATE + first - size // 2:RATE + first + size - size // 2]) for step, first, _ in blocks])
            found["modes"][mode] = {"ring": apart(system, _analysis(mode, [(step, block) for step, _, block in blocks])),
                                    "another phase": apart(system, phase)}
    finally:
        song.unlink()
    return found


def _back(turned: np.ndarray, rate: int) -> np.ndarray:
    common = math.gcd(RATE, rate)
    size = len(turned) // (rate // common) * (RATE // common)
    spectrum = np.fft.rfft(turned.astype(np.float64))
    whole = np.zeros(size // 2 + 1, dtype=complex)
    keep = min(len(spectrum), len(whole))
    whole[:keep] = spectrum[:keep]
    return (np.fft.irfft(whole, size) * (size / len(turned))).astype(np.float32)


def problems(found: dict) -> list[str]:
    """Where the ring is not today's reaction."""
    said = [f"{size}: another sound than the recording" for size, look in found["looks"].items() if found["exact"] and not look["same"]]
    for mode, row in found["modes"].items():
        for name, value in row["ring"].items():
            chance = row["another phase"][name]
            if name == "onsets":
                value, chance = (part["missing"] + part["new"] for part in (value, chance))
            if value > (0.0 if found["exact"] else max(chance / 5, 1e-4)):
                said.append(f"{mode}, {name}: {value} apart, another phase {chance}")
    return said


# ------------------------------------------------------------------------------------------ a real engine worker


class Live:
    """A player in memory that plays by the computer's clock, for whoever reads the ring ``name`` in any process. Its own time
    begins at nought, so what its engine writes is told again in a second memory, with the times moved and nothing else."""

    def __init__(self, song: Path, rate: int) -> None:
        self.player = Player(song, rate)
        self._source = ring.RingReader(self.player.ring)
        view = self._source._map.view
        self.name = f"srpss_audio_{uuid.uuid4().hex}"
        if sys.platform == "win32":
            self._memory = mmap.mmap(-1, len(view), tagname="Local\\" + self.name)
        else:
            file = os.open(f"/dev/shm/{self.name}", os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
            os.ftruncate(file, len(view))
            self._memory = mmap.mmap(file, len(view))
            os.close(file)
        self._memory[:] = view
        lane = layout.LANE.of(view, layout.LANES_AT)
        self._heads, self._sound = (
            [np.frombuffer(memory, kind, lane.blocks * count, at).reshape(lane.blocks, count) for memory in (view, self._memory)]
            for kind, count, at in ((np.uint64, 8, lane.heads), (np.uint8, lane.blockBytes, lane.sound)))
        self._shift = time.perf_counter_ns() - self.player.now()
        self._tell()
        self._lock, self._done = threading.Lock(), threading.Event()
        self._thread = threading.Thread(target=self._run, name="player-in-memory", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._done.wait(0.01):
            with self._lock:
                self.player.until((time.perf_counter_ns() - self._shift) / 1e9)
                self._tell()

    def command(self, kind: str, **values) -> None:
        with self._lock:
            self.player.command(kind, **values)

    def _tell(self) -> None:
        """By the layout's own rules, so whoever reads meanwhile sees that somebody writes. The engine itself is still between
        two moves."""
        (mine, theirs), (sound, copy) = self._heads, self._sound
        for slot in np.flatnonzero(mine[:, 7] != theirs[:, 7]):
            theirs[slot, 0] = mine[slot, 0]
            theirs[slot, 1:7] = mine[slot, 1:7]
            copy[slot] = sound[slot]
            theirs[slot, 7] = mine[slot, 7]
        view, turn = self._source._map.view, int.from_bytes(self._memory[24:32], "little")
        now = layout.NOW.of(view, layout.NOW_AT)
        self._memory[24:32] = (turn // 2 * 2 + 1).to_bytes(8, "little")
        self._memory[layout.NOW_AT:layout.NOW_AT + layout.NOW.size] = layout.NOW.bytes(
            **now._replace(heard=now.heard + self._shift, renewed=now.renewed + self._shift)._asdict())
        self._memory[layout.LANES_AT:layout.LANES_AT + layout.LANE.size] = view[layout.LANES_AT:layout.LANES_AT + layout.LANE.size]
        self._memory[24:32] = (turn // 2 * 2 + 2).to_bytes(8, "little")

    def close(self) -> None:
        self._done.set()
        self._thread.join(5.0)
        self._heads = self._sound = None
        self._memory.close()
        if sys.platform != "win32":
            os.unlink(f"/dev/shm/{self.name}")
        self._source.close()
        self.player.close()


def no_device(_config=None):
    raise RuntimeError("what hears the player never opens a sound device")


def worker_main(request_queue, response_queue, *, diagnostics=None) -> None:
    """The product's engine worker in a process where nothing could open a sound device."""
    from core.visualizer_engine.engine_worker import visualizer_worker_main
    from widgets.spotify_visualizer import audio_worker

    audio_worker.create_audio_capture = no_device
    visualizer_worker_main(request_queue, response_queue, diagnostics=diagnostics)


def in_a_worker(song: Path, rate: int, mode: str, *, seconds: float = 3.0) -> dict:
    """A real engine worker hears the ring by its name: the highest bar at every look while the song plays, and for a while
    after it was paused. ``report`` is the worker's own."""
    from core.process.supervisor import ProcessSupervisor
    from core.process.types import MessageType, WorkerType
    from core.visualizer_engine.packet_mailbox import PacketMailbox
    from tools.visualizer_replay.live_engine_gate import GENERATION, declare_card_to_worker

    supervisor = ProcessSupervisor()
    supervisor.register_worker_factory(WorkerType.VISUALIZER, worker_main)
    live, reader = None, PacketMailbox(role="reader")

    def ask(kind, payload: dict) -> dict:
        answer = supervisor.send_request_and_await_response(WorkerType.VISUALIZER, kind, payload, timeout_ms=60_000)
        if answer is None or not answer.success:
            raise RuntimeError(f"{kind.value}: {answer and answer.error}")
        return answer.payload

    def bars(for_s: float) -> list[float]:
        found, end, pause = [], time.perf_counter() + for_s, threading.Event()
        while time.perf_counter() < end:
            frame = reader.take()
            if frame is not None:
                found.append(max(frame.state.common.bars))
            pause.wait(0.02)
        return found

    try:
        if not supervisor.start(WorkerType.VISUALIZER):
            raise RuntimeError("the engine worker did not start")
        ask(MessageType.VIS_CONFIGURE, {"mapping": reader.mapping_name, "mode": mode, "runtime_generation": GENERATION,
                                        "inputs": "live", "order": "free", "cadence": "worker"})
        declare_card_to_worker(supervisor, mode)
        live = Live(song, rate)
        started = ask(MessageType.VIS_START, {"playing": True, "ring": live.name})
        playing = bars(seconds)
        live.command("pause")
        bars(1.5)      # they fall in their own time, down to the engine's dead zone of 0.008
        standing = bars(seconds / 2)
        live.command("play")
        bars(0.5)
        again = bars(seconds / 2)
        return {"mode": mode, "started": started, "playing": playing, "standing": standing, "again": again,
                "report": ask(MessageType.VIS_STOP, {})["report"]}
    finally:
        supervisor.shutdown()
        reader.close()
        if live is not None:
            live.close()


def sound_of(path: Path) -> np.ndarray:
    from core.visualizer_engine.recorded_capture import pcm_from_capture_histories
    from widgets.spotify_visualizer.feature_frame import load_jsonl

    pcm, rate = pcm_from_capture_histories(load_jsonl(path).frames)
    if rate != RATE:
        raise ValueError(f"{path.stem} was recorded at {rate}")
    return np.asarray(pcm, dtype=np.float32)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--smp", action="store_true", required=True, help="the player's gate (core/smp.py)")
    parser.add_argument("--recording", nargs="*", help="limit to these recording stems")
    parser.add_argument("--rates", nargs="*", type=int, default=[RATE, 44100, 96000])
    parser.add_argument("--modes", nargs="*", default=modes())
    parser.add_argument("--seconds", type=float, default=30.0)
    parser.add_argument("--loudness", type=float, help="how loud the song is mastered, in LUFS; the player is told so")
    parser.add_argument("--worker", action="store_true", help="also let a real engine worker hear the ring")
    parser.add_argument("--out", type=artifact_paths.evidence_arg, required=True)
    args = parser.parse_args(argv)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    from PySide6.QtCore import QCoreApplication

    app = QCoreApplication.instance() or QCoreApplication([])
    report, said = {"level": visualizer_sound.LEVEL, "lead_s": visualizer_sound.LEAD_S, "loudness": args.loudness, "recordings": {}}, []
    paths = [path for path in sorted(RECORDINGS.glob("*.jsonl")) if not args.recording or path.stem in args.recording]
    if not paths:
        parser.error(f"no such recording in {RECORDINGS}")
    with artifact_paths.scratch("player_sound_gate") as folder:
        for path in paths:
            pcm = sound_of(path)[:round((args.seconds + 1.0) * RATE)]
            row = report["recordings"][path.stem] = {}
            for rate in args.rates:
                row[rate] = both_ways(pcm, rate, tuple(args.modes), args.seconds, folder, args.loudness)
                wrong = problems(row[rate])
                said += [f"{path.stem} at {rate}, {line}" for line in wrong]
                print(f"[PLAYER_SOUND] {path.stem} at {rate}: {len(wrong)} problems {row[rate]['looks']}", flush=True)
                args.out.write_text(json.dumps(report, indent=1), encoding="utf-8")
        if args.worker:
            found = in_a_worker(write_song(folder / "worker.wav", pcm, RATE), RATE, args.modes[0])
            report["worker"] = found
            if not (statistics.median(found["playing"]) > 0.05 and max(found["standing"]) < 0.01 and statistics.median(found["again"]) > 0.05):
                said.append("the worker does not show what the player plays")
            print(f"[PLAYER_SOUND] worker, {found['mode']}: highest bar {statistics.median(found['playing']):.3f} while it plays, "
                  f"{max(found['standing']):.3f} while it stands, {statistics.median(found['again']):.3f} again", flush=True)
    app.processEvents()
    report["problems"] = said
    args.out.write_text(json.dumps(report, indent=1), encoding="utf-8")
    print("\n".join(said) or "[PLAYER_SOUND] both ways are the same", flush=True)
    return 1 if said else 0


if __name__ == "__main__":
    raise SystemExit(main())
