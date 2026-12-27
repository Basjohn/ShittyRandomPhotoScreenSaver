"""What the sound picture (``tools/smp_sound_picture.py``) says of a song, on the real core and in memory."""
from __future__ import annotations

import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

from core.smp import SMP_FLAG
from smp.audio import loader
from tools import smp_sound_picture as pictures

RATE = 48000


def _there() -> bool:
    try:
        loader.load()
    except loader.AudioCoreUnavailable:
        return False
    return True


@pytest.fixture(autouse=True)
def _gate(monkeypatch):
    monkeypatch.setattr("sys.argv", ["smp_sound_picture.py", SMP_FLAG])


def _tone(level: float, seconds: float) -> np.ndarray:
    one = 10 ** (level / 20) * np.sin(2 * np.pi * 997 * np.arange(int(seconds * RATE)) / RATE)
    return np.stack([one, one], axis=1)


def test_loudness_is_the_standards():
    """BS.1770: a tone of 997 Hz at -20 dBFS on both channels has -20 LUFS. Control: at half the height it has 6 less."""
    assert np.allclose(pictures.loudness(_tone(-20, 5)), -20.0, atol=0.1)
    assert np.allclose(pictures.loudness(_tone(-20, 5) / 2), -26.0, atol=0.1)


def test_a_song_with_quiet_places_comes_nearer_together_at_night_and_is_drawn(tmp_path, monkeypatch):
    monkeypatch.setattr("sys.argv", ["smp_sound_picture.py", SMP_FLAG])
    if not _there():
        pytest.skip("the audio core is not built here")
    song = tmp_path / "quiet and loud 雪.wav"
    sound = np.concatenate([_tone(level, 12) for level in (-30, -12, -30)])
    with wave.open(str(song), "wb") as file:
        file.setnchannels(2), file.setsampwidth(2), file.setframerate(RATE)
        file.writeframes((sound * 32767).astype("<i2").tobytes())
    seen = pictures.look(str(song), "night")
    off, on = seen["both"]
    assert off["span"] == pytest.approx(18, abs=1) and on["span"] < off["span"] - 4
    assert len(off["low"]) == len(on["low"]) == 360                    # the same time of the song stands under itself
    path = tmp_path / "picture.png"
    pictures.picture([seen], "night", path)
    from PySide6.QtGui import QImage

    image = QImage(str(path))
    colours = {image.pixelColor(x, y).name() for x in range(0, image.width(), 2) for y in range(0, image.height(), 2)}
    assert set(pictures.COLOURS) <= colours


def test_the_names_of_songs_are_written_in_any_language(tmp_path):
    """Into a pipe, as a log is written. The file is none, so nothing but its name is said."""
    root = Path(pictures.__file__).resolve().parents[1]
    if not _there():
        pytest.skip("the audio core is not built here")
    song = tmp_path / "雪の華.mp3"
    song.write_bytes(b"no music")
    done = subprocess.run([sys.executable, "tools/smp_sound_picture.py", "night", str(song)], cwd=root, capture_output=True, timeout=120)
    assert done.returncode == 1 and "雪の華: " in done.stdout.decode("utf-8"), done.stderr.decode("utf-8", "replace")


def test_a_file_that_is_no_song_is_said(tmp_path):
    if not _there():
        pytest.skip("the audio core is not built here")
    broken = tmp_path / "broken.mp3"
    broken.write_bytes(b"no music")
    assert pictures.look(str(broken), "night")["reason"]
