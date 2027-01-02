"""A small window that plays files through the player's audio core, for finding files it does wrong. No player yet: no list,
no seek bar, nothing saved. Run: python tools/smp_player.py

It says what a file calls its song, what the core read in it, which gain it uses, where a file is damaged and why one is
refused. A song without a title is shown by its file's name. Several files are played one after the other; files opened
later take their place. A song without a loudness of its own is measured beside the playing: the one that follows is
played at the loudness that was found, the one that is heard already keeps its own until it is played again.

It opens the sound device on Play and on nothing else, shares it with every other program and lets go of it three seconds
after a Pause. The volume begins at -10 dB every time, and the core lets it rise slowly, however fast the hand. A curve
of the equalizer never makes a song's loudest place louder: it makes everything else quieter. Night Mode turns loud
places down and quiet ones up, by a plan of the whole song: it is there as soon as the song has been measured, and until
then nothing is done. Skip PC effects goes past the equalizer, the leveling and whatever else the PC does to its
sound, for this player alone and where the device offers it; what the device itself does stays. The module that can do this
is the window's own (``_srpss_audio_listener``); it comes with every build of the audio core (``python
tools/github_remote_build.py run --target audio_module``).

    python tools/smp_player.py --memory       no device and no sound: for tests and pictures
"""
from __future__ import annotations

import argparse
import sys
import time
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Iterable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QStandardPaths, Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget,
)

from tools.admin_drops import let_files_in
from ui.settings_theme_qss import render_qss_color
from ui.settings_theme_runtime import get_active_settings_theme
from ui.tabs.shared_styles import bind_shared_styles
from ui.widgets.styled_combo_box import StyledComboBox

FIRST_DB, LEAST_DB = -10, -60          # no start is as loud as the file; below the least there is silence
TICK_MS = 50
AGAIN_SECONDS = 5.0                     # after which a question is asked again that the system had no thread or memory for
MEMORY_RATE = 48000
FILTER = "Music (*.wav *.aif *.aiff *.aifc *.flac *.oga *.ogg *.opus *.mp3 *.m4a *.m4b *.mp4 *.aac *.wv *.ape);;All files (*)"
MUSIC = {word[1:] for word in FILTER.split(";;")[0].strip("Music ()").split()}
CODECS = {"pcm": "PCM", "flac": "FLAC", "mp3": "MP3", "opus": "Opus", "vorbis": "Vorbis", "alac": "ALAC", "wavpack": "WavPack",
          "aac": "AAC", "ape": "APE"}
LOSSY = {"mp3", "opus", "vorbis", "aac"}
GAINS = {"measured": "Measured", "lame": "LAME", "sound_check": "Sound Check", "loudness_box": "MP4 loudness",
         "broadcast": "broadcast loudness", "volume_frame": "ID3 volume", "replaygain": "ReplayGain", "r128": "R128"}
LIMITS = {"peak": "held back, or its loudest place would be too loud", "unknown_peak": "not made louder, as its peak is not known",
          "speakers": "quieter, so that all its channels fit into these speakers", "most": "no song is raised by more"}


def _band(kind: str, frequency: float, gain: float, width: float) -> dict[str, Any]:
    return {"kind": kind, "frequency": frequency, "gain": gain, "width": width}


# To hear what the equalizer does. The last one is ten sliders, from 32 Hz to 16 kHz.
CURVES: dict[str, dict[str, Any] | None] = {
    "Flat": None,
    "Deep bass": {"bands": [_band("low_shelf", 80, 8, 2), _band("bell", 250, -2, 1.5)]},
    "Warm": {"bands": [_band("low_shelf", 180, 3, 2.5), _band("high_shelf", 5000, -4, 2.5)]},
    "Voices": {"bands": [_band("low_shelf", 120, -8, 2), _band("bell", 300, -2, 1), _band("bell", 2800, 5, 1.6)]},
    "Bright": {"bands": [_band("bell", 3500, 2, 1.5), _band("high_shelf", 9000, 6, 2)]},
    "Low volume": {"sliders": [8, 6, 3, 1, 0, 0, 0, 1, 3, 5]},
}
# What becomes of a song in stereo. The two in the middle need more than two speakers.
SPEAKERS: dict[str, dict[str, Any] | None] = {
    "As recorded": None,
    "Everywhere": {"upmix": "everywhere"},
    "Surround": {"upmix": "surround"},
    "Headphones": {"kind": "headphones", "crossfeed": 0.6},
}
# For listening at low volume: loud places are turned down and quiet ones up.
NIGHTS: dict[str, dict[str, Any]] = {"Off": {}, "On": {"night": True}}
# The leading voice further forward, along the line that measuring the song has found.
VOICES: dict[str, dict[str, Any]] = {"Off": {}, "On": {"voice": True}}
# Whether the sound goes past what the PC does to it: an equalizer, a leveling of the loudness and the like.
SKIPS: dict[str, bool] = {"Off": False, "On": True}
# How a song follows the one before it.
JOINS: dict[str, dict[str, Any]] = {
    "Gapless": {},
    "Fade 3 s": {"join": "fade", "seconds": 3.0},
    "Crossfade 5 s": {"join": "crossfade", "seconds": 5.0},
}


class Songs:
    """The files in their order. The engine has one more than it plays; the rest waits here."""

    def __init__(self, engine: Any, core: Any) -> None:
        self.engine, self._core = engine, core
        self.files: list[Path] = []
        self.names: dict[int, str] = {}            # by the number of its track, and so are the next five
        self.said: dict[int, dict[str, Any]] = {}  # what a file says of itself
        self.damage: dict[int, str] = {}
        self.ends: dict[int, str] = {}             # why a file was refused, or broke off
        self.measured: dict[int, dict[str, Any]] = {}
        self._kept: dict[tuple[Path, int, int], dict[str, Any]] = {}  # what was measured, by the file as it was then
        self._asked: set[int] = set()              # the tracks whose files are read beside the playing, or were
        self._unasked: dict[int, Path] = {}        # those that are still to be asked, and from when on
        self._ask_from = 0.0
        self._jobs: list[tuple[int, Path, Any, Future, Callable[[int, dict[str, Any]], None]]] = []
        self._helper = ThreadPoolExecutor(1, "asking")
        self.trouble = ""                          # what is wrong with the device
        self.playing = False                       # what the listener wants
        self.finished = False
        self._waiting: deque[tuple[int, Path]] = deque()
        self._given: tuple[int, int, Path] | None = None     # the command that gave the last file, and that file
        self._answered = True
        self._over: set[int] = set()
        self._number = self._track = self._seen = 0
        self.send("volume", level=level_of(FIRST_DB))  # first: a device nobody knows begins no louder than what was said before
        self._device: dict[str, Any] = {"speakers": None, "raw": False}  # what holds for every device alike: this player knows none apart
        self.sound(*(next(iter(names)) for names in (CURVES, SPEAKERS, NIGHTS, VOICES, JOINS)))
        self.state = engine.state()

    def sound(self, curve: str, speakers: str, night: str, voice: str, join: str) -> None:
        self.send("sound", gain="track", equalizer=CURVES[curve], **NIGHTS[night], **VOICES[voice], **JOINS[join])
        self._hold(speakers=SPEAKERS[speakers])

    def skip(self, effects: str) -> None:
        self._hold(raw=SKIPS[effects])

    def _hold(self, **wish: Any) -> None:
        if (device := {**self._device, **wish}) != self._device:
            self._device = device
            self.send("devices", other={"volume": 1.0, **device})

    def send(self, kind: str, **wish: Any) -> int:
        self._number += 1
        self.engine.command(self._number, kind, **wish)
        return self._number

    def open(self, files: Iterable[Path]) -> None:
        """These take the place of all others. They are heard at once only if something is heard now."""
        self.read()
        if not self.playing:
            self.send("pause")                     # they wait for the next press on Play
        self.files = list(files)
        self.stop_asking()
        for of_the_old in (self._waiting, self.names, self.said, self.damage, self.ends, self.measured, self._asked, self._unasked):
            of_the_old.clear()
        self.trouble = ""
        self.finished = False
        for file in self.files:
            self._track += 1
            self.names[self._track] = file.name or str(file)
            self._waiting.append((self._track, file))
        self._give(first=True)

    def _give(self, *, first: bool = False) -> None:
        track, file = self._waiting.popleft()
        known = self._kept.get(self._mark(file))
        wish = {"track": track, "path": str(file)}
        if known:                                  # so it is right from its first moment on, however often it is played
            self.measured[track], wish["measured"] = known, self._numbers(known)
        if first or self.state["phase"] in ("empty", "ended"):
            number = self.send("track", **wish)
        else:
            number = self.send("next", **wish, after=self.state["track"])
        self._given, self._answered = (number, track, file), False
        if track not in self._asked:
            self._unasked[track] = file
        self._ask()

    def _ask(self) -> None:
        """What each of these files says of itself and how loud it is, as far as that is not known."""
        if time.monotonic() < self._ask_from:
            return
        for track, file in [one for one in self._unasked.items() if all(one[0] != job[0] for job in self._jobs)]:
            del self._unasked[track]
            self._asked.add(track)
            mark = self._mark(file)
            questions: list[tuple[Any, Callable[[int, dict[str, Any]], None]]] = []
            if track not in self.said:
                questions.append((self._core.Probe, self.said.__setitem__))
            if track not in self.measured:
                questions.append((self._core.Measure, lambda of, found, mark=mark: self._tell_measured(of, found, mark)))
            for question, answer in questions:
                job = question(str(file))
                self._jobs.append((track, file, job, self._helper.submit(job.run), answer))

    @staticmethod
    def _mark(file: Path) -> tuple[Path, int, int]:
        """The file as it is now: one that was changed is another one."""
        try:
            is_now = file.stat()
        except OSError:
            return file, 0, 0
        return file, is_now.st_size, is_now.st_mtime_ns

    @staticmethod
    def _numbers(found: dict[str, Any]) -> dict[str, Any]:
        return {key: found[key] for key in ("loudness", "peak", "mixture", "line", "voice")}

    def stop_asking(self) -> None:
        for _, _, job, _, _ in self._jobs:
            job.stop()
        self._jobs.clear()

    def close(self) -> None:
        self.stop_asking()
        self._helper.shutdown()

    def _take_answers(self) -> None:
        for one in [one for one in self._jobs if one[3].done()]:
            self._jobs.remove(one)
            track, file, _, done, answer = one
            try:
                found = done.result()
            except RuntimeError:                   # no thread or no memory for it just now: the song plays on, and it is asked again
                self._asked.discard(track)
                self._unasked[track] = file
                self._ask_from = time.monotonic() + AGAIN_SECONDS
            else:
                answer(track, found)
        self._ask()

    def _tell_measured(self, track: int, found: dict[str, Any], mark: tuple[Path, int, int]) -> None:
        """The engine gets the numbers as soon as they are there. What counts now and what later is its own rule."""
        if found["format"]["rate"]:
            self.measured[track] = self._kept[mark] = found
            self.send("measured", track=track, measured=self._numbers(found))

    def title(self, track: int) -> str:
        """Its title and its artists. Without a title there is nothing to show."""
        said = self.said.get(track)
        return " · ".join(filter(None, (said["title"], ", ".join(said["artists"])))) if said and said["title"] else ""

    def read(self) -> None:
        """What has become of everything, and the next file for the engine when it has none behind the one it plays."""
        self._take_answers()
        self.state = state = self.engine.state()
        for result in state["results"]:
            if result["serial"] > self._seen:
                self._seen = result["serial"]
                self._take(result)
        for frame, frames, exact in state["gaps"][:1]:
            rate, others = state["format"]["rate"], len(state["gaps"]) - 1
            if state["track"] in self.names and rate:
                place = f"{clock(frame / rate)}.{frame * 100 // rate % 100:02d}"
                self.damage[state["track"]] = (
                    f"damaged at {place}, {'' if exact else 'about '}{frames / rate:.2f} s are silent"
                    + (f", and {others} more place{'s' * (others > 1)}" if others else ""))
        if not self._answered:
            return
        over = self._given is None or self._given[1] in self._over
        if self._waiting:
            if over or self._given[1] == state["track"]:
                self._give()
        elif self._given and over and state["phase"] in ("empty", "ended") and not self.finished:
            self.finished, self.playing = True, False

    def _take(self, result: dict[str, Any]) -> None:
        kind, of, reason = result["kind"], result["of"], result["reason"]
        if kind == "output_failed":
            self.trouble, self.playing = reason, False
        elif kind in ("track_ended", "track_failed"):
            self._over.add(of)
            if of in self.names and result["fault"]:
                self.ends[of] = reason if kind == "track_failed" else f"it breaks off: {reason}"
        elif self._given and of == self._given[0]:
            self._answered = True
            if kind == "refused":                  # the song before it was over just then: once more
                self._waiting.appendleft(self._given[1:])
                self._given = None

    def troubles(self) -> list[str]:
        told = [self.trouble] if self.trouble else []
        for track, name in self.names.items():
            if what := [text[track] for text in (self.damage, self.ends) if track in text]:
                told.append(f"{name}: {'; '.join(what)}")
        return told


def level_of(decibels: float) -> float:
    return 0.0 if decibels <= LEAST_DB else 10.0 ** (decibels / 20.0)


def clock(seconds: float) -> str:
    whole = int(seconds)
    return f"{whole // 3600}:{whole // 60 % 60:02d}:{whole % 60:02d}" if whole >= 3600 else f"{whole // 60}:{whole % 60:02d}"


def facts(state: dict[str, Any], measured: dict[str, Any] | None) -> str:
    """What the core read in the file, where it is in it, what it does to its loudness, and how loud it was measured."""
    form = state["format"]
    waiting = ["waiting for the drive"] if state["waiting"] else []
    if not form["rate"]:
        return " · ".join(["Opening…"] + waiting) if state["phase"] == "opening" else ""
    channels = {1: "mono", 2: "stereo"}.get(form["channels"], f"{form['channels']} channels")
    channels += " without its full width" if state["not_played"] == "width" else ""
    parts = [CODECS.get(state["codec"], state["codec"]), f"{form['rate'] / 1000:g} kHz"]
    if state["codec"] not in LOSSY:
        parts.append(f"{form['bits']} bit{' float' if form['type'].startswith('f') else ''}")
    track, frame = state["at"]
    place = clock((frame if track == state["track"] else 0) / form["rate"])
    parts += [channels, f"{place} of {clock(state['frames'] / form['rate'])}" if state["frames"] >= 0 else place]
    gain = state["gain"]
    stored = GAINS.get(gain["source"], gain["source"])
    parts.append((f"{stored} {gain['given']:+.1f} dB" if stored else f"{gain['given']:+.1f} dB" if gain["given"] else "no gain stored")
                 + (f" ({LIMITS.get(gain['limit'], gain['limit'])})" if gain["limit"] else ""))
    if measured:
        parts.append("silent" if measured["loudness"] is None else f"{measured['loudness']:.1f} LUFS")
    return " · ".join(parts + waiting)


class PlayerWindow(QWidget):
    def __init__(self, engine: Any, core: Any, *, memory: bool) -> None:
        """``engine``: one of the audio core's. ``core``: its module, which reads files beside it."""
        super().__init__()
        self.engine, self.memory = engine, memory
        self.songs = Songs(engine, core)
        self._time = time.monotonic()
        self.setWindowTitle("SRPSS · Audio core test player" + (" · no sound" if memory else ""))
        self.setMinimumWidth(1200)
        self.setAcceptDrops(True)
        self._apply_style()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        self.name, self.facts, self.notes = (QLabel() for _ in range(3))
        self.name.setObjectName("name")
        self.facts.setObjectName("secondary")
        for label in (self.name, self.facts, self.notes):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            layout.addWidget(label)
        layout.addStretch(1)
        layout.addSpacing(8)
        row, lists = QHBoxLayout(), QHBoxLayout()
        for one in (row, lists):
            one.setSpacing(12)
        self.open_button, self.play_button = QPushButton("Open files"), QPushButton("Play")
        self.play_button.setObjectName("primary")
        self.play_button.setMinimumWidth(96)
        self.volume = QSlider(Qt.Orientation.Horizontal)
        self.volume.setRange(LEAST_DB, 0)          # even steps of loudness
        self.volume.setValue(FIRST_DB)
        self.volume.setPageStep(5)
        self.volume.setAccessibleName("Volume")
        self.volume.setMinimumHeight(24)           # its knob is higher than the style takes it for
        self.volume_text = QLabel()
        self.volume_text.setObjectName("secondary")
        self.volume_text.setMinimumWidth(52)
        self.volume_text.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.curve, self.speakers, self.night, self.voice, self.skip, self.join = (StyledComboBox(size_variant="compact") for _ in range(6))
        for box, names, said, heard in (
                (self.curve, CURVES, "Curve of the equalizer", self._sound), (self.speakers, SPEAKERS, "Speakers", self._sound),
                (self.night, NIGHTS, "Night Mode", self._sound),
                (self.voice, VOICES, "Voice Boost", self._sound), (self.skip, SKIPS, "Skip PC effects", self.songs.skip),
                (self.join, JOINS, "How songs follow each other", self._sound)):
            bind_shared_styles(box, "COMBOBOX_STYLE")
            box.addItems(list(names))
            box.setAccessibleName(said)
            box.currentTextChanged.connect(heard)
        for widget in (self.open_button, self.play_button, QLabel("Volume")):
            row.addWidget(widget)
        row.addWidget(self.volume, 1)
        row.addWidget(self.volume_text)
        for name, box in (("Curve", self.curve), ("Speakers", self.speakers), ("Night Mode", self.night), ("Voice Boost", self.voice),
                          ("Skip PC effects", self.skip), ("Songs", self.join)):
            lists.addWidget(QLabel(name))
            lists.addWidget(box)
        lists.addStretch(1)
        layout.addLayout(row)
        layout.addLayout(lists)
        self.open_button.clicked.connect(self._choose)
        self.play_button.clicked.connect(self._pressed)
        self.volume.valueChanged.connect(self._louder)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(TICK_MS)
        self._show()

    def _sound(self) -> None:
        self.songs.sound(self.curve.currentText(), self.speakers.currentText(), self.night.currentText(), self.voice.currentText(),
                         self.join.currentText())

    def _louder(self, decibels: int) -> None:
        self.songs.send("volume", level=level_of(decibels))
        self._show()

    def _apply_style(self) -> None:
        theme = get_active_settings_theme()

        def css(token: str) -> str:
            return QColor(*theme.color(token).as_tuple()).name()       # solid: nothing lies under this window's fills

        # A switched-off button's words, as Settings draws them; much of their dimness is their alpha.
        off = render_qss_color(theme.color("control.ghost_action.disabled_text"))

        self.setStyleSheet(f"""
            QWidget {{ background: {css('bucket.open.surface')}; color: {css('text.primary')}; }}
            QLabel#name {{ font-size: 13pt; font-weight: 600; }}
            QLabel#secondary {{ color: {css('text.secondary')}; }}
            QPushButton {{ background: {css('bucket.closed.surface')}; border: 1px solid {css('bucket.closed.border')};
                border-radius: 8px; padding: 8px 16px; }}
            QPushButton:hover {{ background: {css('bucket.closed.hover_surface')}; }}
            QPushButton#primary {{ background: {css('text.primary')}; color: {css('bucket.open.surface')}; font-weight: 600; }}
            QPushButton#primary:disabled {{ background: {css('bucket.closed.surface')}; color: {off}; }}
            QSlider::groove:horizontal {{ height: 6px; border-radius: 3px; background: {css('control.input.surface')}; }}
            QSlider::sub-page:horizontal {{ border-radius: 3px; background: {css('text.secondary')}; }}
            QSlider::handle:horizontal {{ width: 16px; margin: -5px 0; border-radius: 8px; background: {css('text.primary')}; }}
        """)

    # ------------------------------------------------------------------------------------------------ the listener's hands
    def _choose(self) -> None:
        folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MusicLocation)
        names, _filter = QFileDialog.getOpenFileNames(self, "Open files", folder, FILTER)
        self.open(Path(name) for name in names)

    def dragEnterEvent(self, event) -> None:
        if any(url.isLocalFile() for url in event.mimeData().urls()):
            event.setDropAction(Qt.DropAction.CopyAction)   # a drop that says "moved" tells Explorer to delete the file
            event.accept()

    def dropEvent(self, event) -> None:
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        self.open(Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile())

    def open(self, files: Iterable[Path]) -> None:
        """Files as they are, whatever their names, and of a folder all its music in the order of its names."""
        chosen, given = [], list(files)
        for path in given:
            chosen += sorted(file for file in path.rglob("*") if file.suffix.lower() in MUSIC) if path.is_dir() else [path]
        if chosen:
            self.songs.open(chosen)
        elif given:
            self.songs.trouble = f"{given[0].name}: there is no music in this folder."
        self._show()

    def _pressed(self) -> None:
        """The listener's own press on Play, and the only place in the repository that tells the core of one."""
        songs = self.songs
        if songs.playing:
            songs.playing = False
            songs.send("pause")
        else:
            if songs.finished:
                songs.open(songs.files)
            songs.playing, songs.trouble = True, ""
            songs.send("play", press=True)
        self._show()

    # ------------------------------------------------------------------------------------------------ what goes on by itself
    def tick(self) -> None:
        now = time.monotonic()
        passed, self._time = min(now - self._time, 0.25), now
        if self.memory:
            self.engine.advance(round(passed * MEMORY_RATE))
        self.songs.read()
        self._show()

    def _show(self) -> None:
        songs, state = self.songs, self.songs.state
        self.play_button.setText("Pause" if songs.playing else "Play")
        self.play_button.setEnabled(bool(songs.files))
        value = self.volume.value()
        self.volume_text.setText("silent" if value <= LEAST_DB else f"{value} dB")
        name = songs.names.get(state["track"], "")
        behind = sum(track > state["track"] for track in songs.names) if name else 0
        title = songs.title(state["track"])
        self.name.setText(((title or name) + (f"   (and {behind} more)" if behind else "")) if name else
                          "Open files, or drop files or a folder here" if not songs.files else "Nothing more to play" if songs.finished else "Opening…")
        read = facts(state, songs.measured.get(state["track"])) if name else ""
        self.facts.setText(" · ".join(filter(None, (name, read))) if title else read)
        device = state["device"]
        offered = any(raw for one, _name, raw in device["all"] if one == device["id"])
        self.skip.setEnabled(offered)
        self.skip.setToolTip("" if offered else device["effects"] or "There is no device to play on.")
        stays = [device["effects"]] if SKIPS[self.skip.currentText()] and device["effects"] else []
        self.notes.setText("\n".join(songs.troubles()[-6:] + stays))

    def closeEvent(self, event) -> None:
        self.timer.stop()
        self.songs.stop_asking()
        self.engine.close()                        # what is heard fades first
        self.songs.close()
        event.accept()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--memory", action="store_true", help="play into memory: no device, no sound")
    parser.add_argument("files", nargs="*", type=Path, help="opened, but not played before you press Play")
    args = parser.parse_args()
    if not args.memory and sys.platform == "win32":
        from tools.private_desktop import on_the_users_desktop

        if not on_the_users_desktop():
            parser.error("nobody sits in front of this desktop: --memory")

    from core.smp import SMP_FLAG
    from smp.audio import loader

    if SMP_FLAG not in sys.argv:
        sys.argv.append(SMP_FLAG)                  # the player's gate, for this process alone
    try:
        core = loader.load(name=loader.LISTENER_NAME)
    except loader.AudioCoreUnavailable as exc:
        print(f"The test player cannot start: {exc.reason}", file=sys.stderr)
        return 1
    engine = core.module.Engine(rate=MEMORY_RATE) if args.memory else core.module.Engine(listener=True)

    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    font = app.font()
    font.setPointSizeF(10)
    app.setFont(font)
    window = PlayerWindow(engine, core.module, memory=args.memory)
    window.open(args.files)
    window.show()
    let_files_in(window)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
