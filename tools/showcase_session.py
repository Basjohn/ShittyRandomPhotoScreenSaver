"""One saver run that shows every slide of a showcase in turn (``tools/d1_run.py --showcase-session PLAN``).

``tools/showcase_core.py`` writes the plan and starts the run; this module is the part inside the saver process. For each
slide it does, through the product's own owners, what a person would do by hand:

1. the theme (``ui.appearance_selection.select_appearance``), the Visualizer's mode and preset
   (``resolve_visualizer_runtime_preset`` and its one write), display-wide or in its card;
2. the slide's arrangement, written into the spare layout slot and loaded as its number key does
   (``DisplayManager._load_layout_slot``): the app rebuilds its scene once, with the slide's wallpaper as its first image;
3. a rest for the cards and the music to settle, then a few frames read from the window's own swap chain
   (``d1_run._FrameGrab``), saved before the next slide.

Before the app starts, ``install`` puts its stand-ins in place, so a run needs nothing and touches nothing outside its
own folder: **no network** (every connection and name lookup outside this machine is refused and counted), **no player**
(Now Playing and its volume come from the slide's song; Windows' media session and the player's volume are never asked),
and **no Steam key** (the cards read the copied records under the profile those records name). The copied feeds count as
just fetched: a feed card says "CACHED" until its first refresh, which a run without a network never has.
"""
from __future__ import annotations

import atexit
import ipaddress
import json
import re
import socket
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

REPORT_NAME = "showcase_session.json"
#: The layout slot a slide's arrangement is loaded from (the copy's own; key 0).
SPARE_SLOT = "0"
SETTLE_S = 9.0
#: A card may still be without content then (System Stats needs two readings, 10 s apart): so much longer is waited.
FULL_WITHIN_S = 14.0
GRAB_GAP_S = 1.7
REVEAL_LIMIT_S = 75.0
#: Texts a card shows instead of its content.
EMPTY_CARD = re.compile(r"^\s*(loading|connecting|warming)\b|not connected|unavailable|tap to |no (?:items|stories|unread|posts|data)\b",
                        re.IGNORECASE)


class NetworkRefused(OSError):
    """This run has no network."""


class NoNetwork:
    """Refuses every connection and name lookup that leaves this machine; ``attempts`` counts them by host."""

    def __init__(self) -> None:
        self.attempts: dict[str, int] = {}

    @staticmethod
    def local(host: Any) -> bool:
        text = host.decode("ascii", "replace") if isinstance(host, (bytes, bytearray)) else str(host or "")
        if text in ("", "localhost"):
            return True
        try:
            return ipaddress.ip_address(text.split("%", 1)[0]).is_loopback
        except ValueError:
            return False

    def _check(self, host: Any) -> None:
        if not self.local(host):
            name = host.decode("ascii", "replace") if isinstance(host, (bytes, bytearray)) else str(host)
            self.attempts[name] = self.attempts.get(name, 0) + 1
            raise NetworkRefused(f"no network in a showcase run ({name})")

    def install(self, module=socket) -> None:
        guard, base = self, module.socket
        lookup = module.getaddrinfo

        class GuardedSocket(base):
            def connect(self, address):
                guard._admit(self, address)
                return super().connect(address)

            def connect_ex(self, address):
                guard._admit(self, address)
                return super().connect_ex(address)

            def sendto(self, data, *rest):
                guard._admit(self, rest[-1])
                return super().sendto(data, *rest)

        def getaddrinfo(host, *args, **kwargs):
            guard._check(host)
            return lookup(host, *args, **kwargs)

        def by_name(name):
            original = getattr(module, name)

            def checked(host, *args, **kwargs):
                guard._check(host)
                return original(host, *args, **kwargs)
            return checked

        module.socket = module.SocketType = GuardedSocket
        module.getaddrinfo = getaddrinfo
        for name in ("gethostbyname", "gethostbyname_ex", "gethostbyaddr"):
            setattr(module, name, by_name(name))

    def _admit(self, sock, address) -> None:
        if sock.family in (socket.AF_INET, socket.AF_INET6) and isinstance(address, tuple):
            self._check(address[0])


class ShowcaseSession:
    """Runner side; ``plan`` is what ``showcase_core.session_plan`` wrote."""

    def __init__(self, plan: dict, *, out: Path, driver) -> None:
        self.slides = list(plan["slides"])
        self.grabs = max(1, int(plan.get("grabs", 3)))
        self.out, self.driver = Path(out), driver
        self.frames = self.out / "frames"
        self.network = NoNetwork()
        self.index = -1
        self.results: list[dict] = []
        self.failure: str | None = None
        self.began = time.monotonic()
        self._slide_began = self.began
        self._engine = None
        self._timer = None
        self._pending: list = []
        self._held: list = []
        self._done = False

    # -- before the app ------------------------------------------------------------------------------------------------

    def install(self) -> None:
        self.network.install()
        self._stand_in_for_the_player()
        self._stand_in_for_steam()
        self._hand_over_feeds_as_fetched()
        self._show_the_slides_wallpaper()
        self.driver.reveal_hooks.append(self._on_reveal)
        atexit.register(self.finish)

    def _slide(self) -> dict:
        return self.slides[max(0, min(self.index, len(self.slides) - 1))]

    def _stand_in_for_the_player(self) -> None:
        from core.media import media_controller, spotify_volume
        session = self

        class SlideSong(media_controller.BaseMediaController):
            """The current slide's song, playing. It has no transport: nothing here could reach a player."""

            def get_current_track(self):
                song = session._slide()["song"]
                length = int(song["seconds"] * 1000)
                position = int(length * song["at"] + (time.monotonic() - session._slide_began) * 1000)
                state = media_controller.MediaPlaybackState.PLAYING
                return media_controller.MediaTrackInfo(
                    title=song["title"], artist=song["artist"], album=song["album"], album_artist=song["artist"],
                    state=state, can_play_pause=True, can_play=True, can_pause=True, can_toggle_play_pause=True,
                    can_next=True, can_previous=True, can_seek=True, artwork=Path(song["cover"]).read_bytes(),
                    source_app_user_model_id="Spotify.exe", position_ms=min(position, length), duration_ms=length)

            def play_pause(self, desired_state=None) -> bool:
                return False

            def next(self) -> bool:
                return False

            def previous(self) -> bool:
                return False

            def seek_fraction(self, fraction: float) -> bool:
                return False

        class SlideVolume:
            process_targets: tuple[str, ...] = ()          # none: the product then listens to no audio session

            def __init__(self, provider: str = "spotify") -> None:
                self.level = 0.7

            def is_available(self) -> bool:
                return True

            def get_volume(self) -> float:
                return self.level

            def set_volume(self, level: float) -> bool:
                return False

            def configure_volume_target(self, *_args, **_kwargs) -> bool:
                return True                                # there is a player: the volume bar shows

        media_controller.create_media_controller = (
            lambda thread_manager=None, app_filter="spotify": SlideSong(thread_manager))
        spotify_volume.SpotifyVolumeController = SlideVolume

    def _stand_in_for_steam(self) -> None:
        """The cached records' own profile, with a key that is none: read before the cards' modules are imported."""
        from core.steam import credentials
        from tools.showcase_data import steam_identity

        steam_id = steam_identity(self.out / "profile")
        payload = metadata = None
        if steam_id is not None:
            payload = credentials.SteamCredentialPayload(api_key="none", profile_identifier=steam_id)
            metadata = credentials.SteamCredentialMetadata(
                profile_cache_key=credentials.derive_profile_cache_key(steam_id), provider_mode="steam_web_api",
                updated_at=None)
        status = credentials.SteamCredentialStorageStatus(True, payload is not None, "showcase copy")
        credentials.load_credentials = lambda *_args, **_kwargs: payload
        credentials.read_credential_metadata = lambda *_args, **_kwargs: metadata
        credentials.get_storage_status = lambda *_args, **_kwargs: status

    @staticmethod
    def _hand_over_feeds_as_fetched() -> None:
        from widgets.feed_runtime import FeedRuntimeLease

        deliver = FeedRuntimeLease._accept

        def accept(lease, result, *, from_cache: bool) -> None:
            deliver(lease, result, from_cache=from_cache and result.snapshot is None)

        FeedRuntimeLease._accept = accept

    def _show_the_slides_wallpaper(self) -> None:
        from engine.image_queue import ImageQueue
        from sources.base_provider import ImageMetadata, ImageSourceType
        session = self

        def slide_image(_queue):
            path = Path(session._slide()["wallpaper"])
            return ImageMetadata(source_type=ImageSourceType.FOLDER, source_id=str(path.parent), image_id=str(path),
                                 local_path=path)

        ImageQueue.next = ImageQueue.current = slide_image

    # -- slides --------------------------------------------------------------------------------------------------------

    def _after(self, seconds: float, action) -> None:
        from PySide6.QtCore import Qt, QTimer

        if self._timer is not None:
            self._timer.stop()
        self._timer = QTimer(self._engine)                 # parented: lives as long as the engine
        self._timer.setSingleShot(True)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(lambda: self._guarded(action))
        self._timer.start(int(seconds * 1000))

    def _guarded(self, action) -> None:
        try:
            action()
        except Exception as exc:                          # recorded, and the run ends in order
            import traceback

            self.failure = f"slide {self.index}: {exc!r}"
            self.results.append({"slide": self.index, "ok": False, "error": traceback.format_exc()})
            self._end()

    def _on_reveal(self, engine) -> None:
        if self._done:
            return
        self._engine = engine
        if self.index < 0:                                # the profile as copied: the first slide is loaded over it
            self._after(0.5, self._next_slide)
            return
        self._revealed_s = time.monotonic() - self._slide_began
        self._full_by = time.monotonic() + SETTLE_S + FULL_WITHIN_S
        self._after(SETTLE_S, self._grab_when_full)

    def _next_slide(self) -> None:
        self.index += 1
        if self.index >= len(self.slides):
            self._end()
            return
        self._slide_began = time.monotonic()
        apply_slide(self._engine, self._slide())
        self._after(REVEAL_LIMIT_S, self._never_revealed)

    def _never_revealed(self) -> None:
        raise TimeoutError(f"the scene did not come back within {REVEAL_LIMIT_S:g} s")

    def _grab_when_full(self) -> None:
        """Take the frames once every card has its content; one that never gets any is told in the report."""
        if empty_cards(self.driver._window()) and time.monotonic() < self._full_by:
            self._after(0.5, self._grab_when_full)
            return
        self._grab()

    def _grab(self) -> None:
        from tools.d1_run import _FrameGrab

        window = self.driver._window()
        self._pending.append(_FrameGrab(window, lambda result: self._guarded(lambda: self._grabbed(window, result))))

    def _grabbed(self, window, result) -> None:
        if isinstance(result, Exception):
            raise result
        self._held.append((result, _shown_box(window), empty_cards(window)))
        if len(self._held) < self.grabs:
            self._after(GRAB_GAP_S, self._grab)
            return
        self._save()
        self._next_slide()

    def _save(self) -> None:
        """Written here, between two slides: the next one rebuilds the scene anyway."""
        from PySide6.QtCore import QRect

        from tools.d1_run import frame_image

        self.frames.mkdir(parents=True, exist_ok=True)
        files, lacking = [], {}
        for number, (frame, box, empty) in enumerate(self._held):
            path = self.frames / f"slide_{self.index:02d}_{number}.png"
            image = frame_image(frame).copy(QRect(*box))
            if not image.save(str(path), "PNG", 90):       # 90: quick, still lossless
                raise OSError(f"could not write {path}")
            files.append(path.name)
            lacking.update(dict.fromkeys(empty))
        self.results.append({"slide": self.index, "ok": True, "files": files, "empty": list(lacking),
                             "revealed_s": round(self._revealed_s, 1),
                             "seconds": round(time.monotonic() - self._slide_began, 1)})
        self._held.clear()
        self._pending.clear()

    def _end(self) -> None:
        from tools.d1_run import EXIT_AFTER_REASON

        if self._done:
            return
        self._done = True
        if self._timer is not None:
            self._timer.stop()
        self._write()
        self._engine.stop(reason=EXIT_AFTER_REASON)

    def _write(self) -> None:
        report = {"complete": self.failure is None and len(self.results) == len(self.slides), "failure": self.failure,
                  "slides": self.results, "network_refused": self.network.attempts,
                  "seconds": round(time.monotonic() - self.began, 1)}
        (self.out / REPORT_NAME).write_text(json.dumps(report, indent=1), encoding="utf-8")

    def finish(self) -> None:
        self._write()


def apply_slide(engine, slide: dict) -> None:
    """One slide's theme, Visualizer and arrangement into the copied profile, then the rebuild that shows them."""
    from core.settings.layout_slots import load_layout_slots_map, write_layout_slots_map
    from core.settings.visualizer_mode_registry import build_visualizer_mode_activation, resolve_effective_enabled_modes
    from core.settings.visualizer_preset_indices import resolve_preset_index_from_mapping
    from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY
    from core.settings.visualizer_runtime_preset_cycle import resolve_visualizer_runtime_preset
    from ui.appearance_selection import select_appearance

    settings = engine.settings_manager
    select_appearance(settings, slide["theme"])
    mode, preset = slide["mode"], int(slide["preset"])
    custom = settings.get(VISUALIZER_CUSTOM_STORAGE_KEY) or {}
    section = dict(settings.get_widgets_map()["spotify_visualizer"])
    section.update(mode=mode, enabled=True, expanded_display_requested=bool(slide.get("wide")))
    section["mode_activation"] = build_visualizer_mode_activation(
        [*resolve_effective_enabled_modes(section.get("mode_activation")), mode])
    if slide.get("wide"):
        overlays = dict(section.get("fullscreen_overlays") or {})
        overlays["now_playing"] = {**(overlays.get("now_playing") or {}), "always_show": True}
        section["fullscreen_overlays"] = overlays
    if resolve_preset_index_from_mapping(mode, section) != preset:
        target = resolve_visualizer_runtime_preset(section, custom, mode=mode, index=preset,
                                                   normalize_section=settings.prepare_visualizer_section_for_write)
        section, custom = target.visualizer_config, target.custom_presets
    settings.replace_visualizer_runtime_preset_state(section, custom)
    widgets = settings.get_widgets_map()
    slots = load_layout_slots_map(widgets)
    slots["slots"][SPARE_SLOT] = slide["layout"]
    settings.set_widgets_map(write_layout_slots_map(widgets, slots), emit_change=False)
    if not engine.display_manager._load_layout_slot(SPARE_SLOT):
        raise RuntimeError("the app refused the slide's arrangement")


def _shown_box(window) -> tuple[int, int, int, int]:
    """The part of the window that lies on its display, in frame pixels (the window is a few rows taller)."""
    screen, own, dpr = window.bound_screen.geometry(), window.geometry(), window.devicePixelRatio()
    left, top = round((screen.x() - own.x()) * dpr), round((screen.y() - own.y()) * dpr)
    return max(0, left), max(0, top), round(screen.width() * dpr), round(screen.height() * dpr)


def empty_cards(window) -> list[str]:
    """What the shown cards say instead of their content ("Loading ..."), so a slide that is not full is told."""
    found: dict[str, None] = {}

    def walk(item, opacity: float) -> None:
        opacity *= item.opacity()
        if not item.isVisible() or opacity < 0.05:
            return
        text = item.property("text")
        if isinstance(text, str) and EMPTY_CARD.search(text):
            found[text.strip()[:80]] = None
        for child in item.childItems():
            walk(child, opacity)

    walk(window.contentItem(), 1.0)
    return list(found)


def install(plan_path: str | Path, *, out: Path, driver) -> ShowcaseSession:
    session = ShowcaseSession(json.loads(Path(plan_path).read_text(encoding="utf-8")), out=out, driver=driver)
    session.install()
    return session
