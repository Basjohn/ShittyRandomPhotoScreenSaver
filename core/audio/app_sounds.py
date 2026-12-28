"""The app's own short sounds: a new mail's, and Jedi Mode's of the widget glow. One owner has both.

Every sound is an engine of the audio core of its own (``core_module.py``), made for it and closed behind it. Before the first
sound nothing of the core is loaded, and behind the last one there is no thread, no stream and no timer. First the engine
reads the file, and only then it is told to play: whoever is refused by the file has said so before anything can be heard.
The engine's event brings the news, so nobody looks again and again.

No sound comes late. One that is not heard in time is given up, and so is one whose device is not there or goes away. A disk
may sleep for seconds, so no engine is waited for on the window's thread: one thread of the ThreadManager closes them, one
behind the other, and a disk that never answers holds that one and no other.

Which process may play at all is ``admission.py``'s, asked in the one place that makes such an engine.
"""
from __future__ import annotations

import math
import threading
from collections import deque
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from PySide6.QtCore import QCoreApplication

from core.audio import admission
from core.audio.news import notifier
from core.audio.sound_paths import (
    DEFAULT_NOTIFICATION_SOUND_RELATIVE, default_jedi_mode_sound_path, resolve_jedi_mode_sound_path, resolve_notification_sound_path,
)
from core.logging.logger import get_logger
from core.threading.manager import ThreadManager

logger = get_logger(__name__)

#: What a system's volume mixer calls us where it cannot see it by itself.
NAME = "SRPSS"
#: The files the audio core plays, for a dialog that asks for one.
FILES = "*.ogg *.oga *.opus *.mp3 *.wav *.flac *.m4a *.m4b *.mp4 *.aac *.aif *.aiff *.aifc *.wv *.ape"

JEDI_LEVEL = 0.70
MOST_JEDI = 2
#: Milliseconds until it must be heard. Jedi Mode answers a hand; a mail is still news when a disk had to wake up for it.
JEDI_WITHIN, MAIL_WITHIN = 1000, 10_000
#: What a file of one channel is multiplied by: it comes out of two loudspeakers. Qt did it, too, so both sounds stay as loud
#: as they were.
ONE_CHANNEL = math.sqrt(0.5)
#: Of a file whose two sides are played as one (HE-AAC v2). It plays all the same.
BOTH_AS_ONE = "This sound will be played, but the same on both sides: the file stores its stereo in a way that is not supported yet."
#: So many engines may still wait for their disk to let them go. With that many the disk is dead, and no new one is made.
MOST_CLOSING = 4

_TRACK, _VOLUME, _PLAY, _HUSH = 1, 2, 3, 4        # an engine's commands, by their numbers


def _engine(level: float | None) -> Any:
    """An engine that plays on the system's standard device at that volume. Without one it only reads, into memory."""
    from core.audio import core_module

    if level is None:
        return core_module.load().module.Engine(rate=48000)
    if (why := admission.refused()) is not None:
        raise core_module.AudioCoreUnavailable(f"This run has no sounds: {why}.")
    return core_module.load().module.Engine(app=NAME, volume=level)


#: The tag of each kind's lines in the log.
_TAGS = {"mail": "[NOTIFY_SOUND]", "jedi": "[JEDI_MODE]", "check": "[NOTIFY_SOUND]"}


class _Sound:
    """One engine, from the file's name to the end of its sound."""

    def __init__(self, kind: str, path: Path, level: float | None = None, *, instead: Path | None = None,
                 say: Callable[[str], object] | None = None) -> None:
        self.kind, self.path, self.level = kind, path, level
        self.instead = instead          # the file that is played if this one cannot be
        self.say = say                  # gets the sentence that says why nothing is heard, or something else, or not all of it
        self.engine: Any = None
        self.awake: Any = None          # Qt's own object that hears the engine's event
        self.late: Any = None           # what gives it up when nothing is heard in time
        self.plays = False              # the file is open and the engine was told to play


class AppSounds:
    """The owner of both sounds. Whoever wants one may ask on any thread; everything else is on the window's."""

    def __init__(self, make: Callable[[float | None], Any] = _engine) -> None:
        self._make = make
        self._sounds: list[_Sound] = []
        self._said: set[str] = set()
        self._over = False
        self._lock = threading.Lock()
        self._closes: deque[Any] = deque()      # engines to be closed, the first one at this moment; guarded by the lock
        app = QCoreApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.stop)

    # ------------------------------------------------------------------------------------------------- the two sounds

    def mail(self, path: str, percent: int, failed: Callable[[str], object] | None = None) -> None:
        """A new mail's sound, from a file of the user's choice. One that is still heard gives way to it. If the file cannot be
        played, the default one is. ``failed`` gets a sentence whenever it is not the chosen file that is heard."""
        ThreadManager.run_on_ui_thread(self._mail, str(path or "").strip(), min(max(int(percent), 0), 100) / 100, failed)

    def jedi(self) -> None:
        """Jedi Mode's, two of them at once at most. A third is dropped, never queued."""
        ThreadManager.run_on_ui_thread(self._jedi)

    def check(self, path: str, say: Callable[[str], object]) -> None:
        """Whether a file can be played, without a sound: ``say`` gets the reason if it cannot, and a sentence if it can but not in
        stereo as it was made."""
        ThreadManager.run_on_ui_thread(self._check, Path(path), say)

    def _mail(self, path: str, level: float, failed: Callable[[str], object] | None) -> None:
        default = resolve_notification_sound_path(DEFAULT_NOTIFICATION_SOUND_RELATIVE)
        if not path:
            chosen = default or Path(DEFAULT_NOTIFICATION_SOUND_RELATIVE)
        elif Path(path).is_absolute():
            chosen = Path(path)         # it is the engine that finds out whether it is there: its disk may be asleep
        else:
            chosen = resolve_notification_sound_path(path) or Path(path)
        for sound in self._of("mail"):
            if sound.path == chosen and not sound.plays:
                return                  # its disk is not awake yet, and one sound for both mails is enough
            self._end(sound)
        self._begin(_Sound("mail", chosen, level, instead=default if default != chosen else None, say=failed), MAIL_WITHIN)

    def _jedi(self) -> None:
        if len(self._of("jedi")) >= MOST_JEDI:
            logger.debug("[JEDI_MODE] Dropped event; two sounds are heard already")
            return
        path = resolve_jedi_mode_sound_path(default_jedi_mode_sound_path())
        if path is None:
            self._say("[JEDI_MODE]", "The sound file is missing.")
        else:
            self._begin(_Sound("jedi", path, JEDI_LEVEL), JEDI_WITHIN)

    def _check(self, path: Path, say: Callable[[str], object]) -> None:
        for sound in self._of("check"):
            self._end(sound)
        self._begin(_Sound("check", path, say=say), MAIL_WITHIN)

    # ------------------------------------------------------------------------------------------- from the file to the end

    def _of(self, kind: str) -> list[_Sound]:
        return [sound for sound in self._sounds if sound.kind == kind]

    def _say(self, tag: str, why: str) -> None:
        """One line in the log, once for each reason: a broken file is met again with every mail."""
        if why not in self._said:
            self._said.add(why)
            logger.warning("%s %s", tag, why)

    def _begin(self, sound: _Sound, within: int) -> None:
        if self._over:
            return
        with self._lock:
            stuck = len(self._closes) >= MOST_CLOSING
        if stuck:
            self._fail(sound, "The files of earlier sounds still do not answer.")
            return
        try:
            sound.engine = self._make(sound.level)
        except Exception as exc:        # no such module, no sounds in this run, or a system that gives no way to one
            self._fail(sound, str(exc))
            return
        # The application is its parent: Python alone would destroy it in its own signal, when its sound is over.
        sound.awake = notifier(sound.engine.event(), partial(self._news, sound), QCoreApplication.instance())
        sound.late = ThreadManager.single_shot(within, partial(self._late, sound))
        self._sounds.append(sound)         # only now, with both ways to its end
        sound.engine.command(_TRACK, "track", track=1, path=str(sound.path))

    def _news(self, sound: _Sound) -> None:
        if sound.engine is None:
            return
        state = sound.engine.state()
        phase = state["phase"]
        gone = next((one for one in state["results"] if one["kind"] in ("refused", "track_failed", "output_failed")), None)
        if gone is not None:
            self._end(sound)
            self._fail(sound, gone["reason"], of_the_file=gone["kind"] == "track_failed")
        elif phase == "ended" or (phase == "paused" and sound.kind == "check"):
            self._end(sound)
            if sound.kind == "check" and state["not_played"] == "stereo":
                sound.say(BOTH_AS_ONE)
        elif phase == "playing":
            if state["open"]:           # told to play is not yet heard: a device may take long to open
                sound.late.cancel()
        elif phase == "paused" and not sound.plays:     # the file is open
            sound.plays = True
            # Two sides that are played as one channel are as loud as the two were; a sound made in one is not.
            one = state["format"]["channels"] == 1 and state["not_played"] != "stereo"
            sound.engine.command(_VOLUME, "volume", level=sound.level * (ONE_CHANNEL if one else 1.0))
            sound.engine.command(_PLAY, "play")

    def _late(self, sound: _Sound) -> None:
        if sound.engine is not None:
            self._end(sound)
            self._fail(sound, "The sound device does not answer." if sound.plays else "The file does not answer.")

    def _fail(self, sound: _Sound, why: str, *, of_the_file: bool = False) -> None:
        self._say(_TAGS[sound.kind], f"{sound.path.name}: {why}")
        if of_the_file and sound.instead is not None:
            self._begin(_Sound(sound.kind, sound.instead, sound.level), MAIL_WITHIN)
            why += " The default sound is played instead."
        if sound.say is not None:
            sound.say(why)

    def _end(self, sound: _Sound) -> None:
        """Nothing of it is listened to from here on, and its engine is closed: what is heard fades."""
        self._sounds.remove(sound)
        engine, sound.engine = sound.engine, None
        sound.late.cancel()
        sound.awake.setEnabled(False)   # before the engine takes the event with it
        sound.awake.deleteLater()
        with self._lock:
            self._closes.append(engine)
            waits = len(self._closes) > 1
        if waits:                       # whoever closes the one before it closes this one too; until then it is silent
            engine.command(_HUSH, "pause")
            return
        manager = ThreadManager.get_app_shared()
        try:
            if manager is None:
                raise RuntimeError("the threads are gone")
            manager.submit_io_task(self._close, category="app_sounds.close")
        except RuntimeError:            # at the program's end, where nothing is left to be held up
            self._close()

    def _close(self) -> None:
        """Closes the engines that wait for it, until there is none."""
        while True:
            try:
                self._closes[0].close()
            except Exception:
                logger.warning("[NOTIFY_SOUND] An engine did not close", exc_info=True)
            with self._lock:
                self._closes.popleft()
                if not self._closes:
                    return

    # ------------------------------------------------------------------------------------------------------- the end

    def stop(self) -> None:
        """An event loop is over, and nobody would hear what the engines have to say."""
        for sound in list(self._sounds):
            self._end(sound)

    def end(self) -> None:
        """The program is over: nothing is heard any more, and nothing is taken."""
        self._over = True
        self.stop()


_owner: AppSounds | None = None
_owner_lock = threading.Lock()


def app_sounds() -> AppSounds:
    """The process's one owner, made for whoever asks first."""
    global _owner
    with _owner_lock:
        if _owner is None:
            _owner = AppSounds()
        return _owner


def end() -> None:
    """The program ends: no sound from here on, whoever asks."""
    app_sounds().end()
