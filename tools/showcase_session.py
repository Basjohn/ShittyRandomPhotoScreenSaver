"""One saver run that shows every slide of a showcase in turn (``tools/d1_run.py --showcase-session PLAN``).

``tools/showcase_core.py`` writes the plan and starts the run; this module is the part inside the saver process. For each
slide it does, through the product's own owners, what a person would do by hand:

1. the theme (``ui.appearance_selection.select_appearance``), the Visualizer's mode and preset
   (``resolve_visualizer_runtime_preset`` and its one write), display-wide or in its card;
2. the slide's own texts, put where the app keeps its feeds, posts and mail (``tools/showcase_text.py``);
3. the slide's arrangement, written into the spare layout slot and loaded as its number key does
   (``LayoutSlots.load``): the app rebuilds its scene once, with the slide's wallpaper as its first image;
4. the slide's music from its run-in on, and at its moment one frame read from the window's own swap chain
   (``d1_run._FrameGrab``), saved before the next slide. The passage comes round again, so a slide whose cards are not
   full yet waits for the next time the moment is heard.

Before the app starts, ``install`` puts its stand-ins in place, so a run needs nothing and touches nothing outside its
own folder: **no network** (every connection and name lookup outside this machine is refused and counted), **no player**
(Now Playing and its volume come from the slide's song; Windows' media session and the player's volume are never asked),
**no Steam key** (the cards read the copied records under the profile those records name) and **no reading of this
machine** (System Stats shows a calm example). The copied feeds count as just fetched: a feed card says "CACHED" until its
first refresh, which a run without a network never has.
"""
from __future__ import annotations

import atexit
import contextlib
import ipaddress
import json
import random
import re
import shutil
import socket
import sys
import time
import weakref
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

REPORT_NAME = "showcase_session.json"
#: The layout slot a slide's arrangement is loaded from (the copy's own; key 0).
SPARE_SLOT = "0"
#: The cards have had this long to settle before a slide's moment counts.
SETTLE_S = 7.0
#: How often the moment may come round while a card still waits for its content.
PASSES = 2
REVEAL_LIMIT_S = 75.0
READY_LIMIT_S = 30.0                    # from the scene's return to its first sound and its own wallpaper, fully shown
FRESH_WALLPAPER_S = 2.0                 # what the cards take from the wallpaper behind them follows it within this
#: Texts a card shows instead of its content.
EMPTY_CARD = re.compile(r"^\s*(loading|connecting|measuring)\b|not connected|unavailable|tap to "
                        r"|no (?:items|stories|unread|posts|data)\b", re.IGNORECASE)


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
        self.seed = int(plan.get("seed", 0))
        self.out, self.driver = Path(out), driver
        self.frames = self.out / "frames"
        self.network = NoNetwork()
        self.index = -1
        self.results: list[dict] = []
        self._asked_wallpaper = float("-inf")
        self.failure: str | None = None
        self.began = time.monotonic()
        self._slide_began = self.began
        self._engine = None
        self._timer = None
        self._pending: list = []
        self._done = False
        self._music = contextlib.ExitStack()
        # The session that plays the slide's music; weak: a kept one would hold back the display that is being replaced.
        self._player = lambda: None
        self._asked: float | None = None                   # when the slide's session was told to play
        self._music_began: float | None = None             # when it first heard something

    # -- before the app ------------------------------------------------------------------------------------------------

    def install(self) -> None:
        self.network.install()
        self._stand_in_for_the_player()
        self._stand_in_for_steam()
        self._hand_over_feeds_as_fetched()
        self._show_a_calm_machine()
        self._show_the_slides_wallpaper()
        self._note_when_the_music_begins()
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

    def _show_a_calm_machine(self) -> None:
        """System Stats reads an example of its own for every slide, not what this machine is doing."""
        from dataclasses import replace

        from core.system_stats.source import WholeSystemCpuRamSource
        session, read = self, WholeSystemCpuRamSource.sample

        def sample(source):
            real = read(source)                              # for which figures the card's settings ask
            return replace(real, **{name: value for name, value in calm_machine(session.seed, session.index).items()
                                    if getattr(real, f"{name.split('_')[0]}_status") != "disabled"})

        WholeSystemCpuRamSource.sample = sample

    def _note_when_the_music_begins(self) -> None:
        """A slide's moment is counted from the first sound its session heard: every frame says when its sound was
        captured, on this clock. The session is told to play some tenths of a second earlier."""
        from widgets.spotify_visualizer.engine_worker_link import EngineWorkerLink
        from widgets.spotify_visualizer.runtime_controller import VisualizerRuntimeController
        session, publish = self, VisualizerRuntimeController.publish_render_snapshot

        def noted(method):
            def call(link, playing, **kwargs):
                if playing and link is not session._player():
                    session._player, session._asked, session._music_began = weakref.ref(link), time.monotonic(), None
                return method(link, playing, **kwargs)
            return call

        def heard(controller, logical, *args, **kwargs):
            captured = logical.source_timestamp or 0.0
            if session._music_began is None and session._asked is not None and captured > session._asked:
                session._music_began = captured
            return publish(controller, logical, *args, **kwargs)

        VisualizerRuntimeController.publish_render_snapshot = heard
        EngineWorkerLink.start = noted(EngineWorkerLink.start)
        EngineWorkerLink.set_playing = noted(EngineWorkerLink.set_playing)

    def _play(self, music: dict) -> None:
        """The next sessions of the engine worker play this passage (``recorded_capture_for_testing``)."""
        import numpy as np

        from widgets.spotify_visualizer import engine_worker_link

        self._music.close()
        self._asked = self._music_began = None
        samples = np.load(music["file"])
        self._lead_s, self._loop_s = float(music["lead_s"]), len(samples) / int(music["rate"])
        self._music.enter_context(engine_worker_link.recorded_capture_for_testing(
            pcm=samples, pcm_rate=int(music["rate"])))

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
        except Exception as exc:                          # recorded, and the show goes on
            import traceback

            self.failure = f"slide {self.index}: {exc!r}"
            in_a_row = bool(self.results) and not self.results[-1]["ok"]
            self.results.append({"slide": self.index, "ok": False, "error": traceback.format_exc()})
            self._pending.clear()
            if in_a_row or self.index < 0:                # one slide costs itself; two in a row are the run's own fault
                self._end()
            else:
                self._after(0.5, self._next_slide)

    def _on_reveal(self, engine) -> None:
        if self._done:
            return
        self._engine = engine
        if self.index < 0:                                # the profile as copied: the first slide is loaded over it
            self._after(0.5, self._next_slide)
            return
        now = time.monotonic()
        self._revealed_s = now - self._slide_began
        self._pass = 0
        self._asked_wallpaper = float("-inf")
        self._wait_until_ready(now + SETTLE_S, now + READY_LIMIT_S)

    def _next_slide(self) -> None:
        self.index += 1
        if self.index >= len(self.slides):
            self._end()
            return
        self._slide_began = time.monotonic()
        slide = self._slide()
        if slide.get("texts"):
            lay_out_texts(Path(slide["texts"]), self.out / "profile" / "SRPSS")
        self._play(slide["music"])
        apply_slide(self._engine, slide)
        self._after(REVEAL_LIMIT_S, self._never_revealed)

    def _never_revealed(self) -> None:
        raise TimeoutError(f"the scene did not come back within {REVEAL_LIMIT_S:g} s")

    def _wait_until_ready(self, earliest: float, until: float) -> None:
        """A layout load keeps the windows (since 23 Dec). So the scene can be back before the Visualizer has heard its
        first sound, and it keeps the last slide's wallpaper. An error raised here at once was swallowed by the app's own
        reveal and cost the whole show (24 Dec)."""
        now, shown = time.monotonic(), self._wallpaper_is_up()
        if shown and self._music_began is not None:
            self._wait_for_the_moment(max(earliest, now + FRESH_WALLPAPER_S))
        elif now < until:
            self._after(0.1, lambda: self._wait_until_ready(earliest, until))
        else:
            self._after(0.0, lambda: self._never_ready(shown))

    def _wallpaper_is_up(self) -> bool:
        """Whether the slide's wallpaper stands on its display and no transition runs; asks the app for it until it does."""
        manager, now = self._engine.display_manager, time.monotonic()
        if manager.has_running_transition():
            return False
        shown = list(manager.current_images.values())
        if shown and all(Path(path) == Path(self._slide()["wallpaper"]) for path in shown):
            return True
        if now - self._asked_wallpaper > 1.0:
            self._asked_wallpaper = now
            self._engine._show_next_image(origin="showcase")
        return False

    def _never_ready(self, shown: bool) -> None:
        raise RuntimeError(f"after {READY_LIMIT_S:g} s: " + ("no music was heard" if shown else "the slide's wallpaper was not up"))

    def _wait_for_the_moment(self, earliest: float) -> None:
        self._moment = next_moment(self._music_began + self._lead_s, self._loop_s, earliest)
        self._after(self._moment - time.monotonic(), self._grab_when_full)

    def _grab_when_full(self) -> None:
        """Take the frame at the moment; while a card has no content the next one is waited for, and in the end told."""
        self._pass += 1
        if empty_cards(self.driver._window()) and self._pass < PASSES:
            self._wait_for_the_moment(time.monotonic() + 1.0)
            return
        from tools.d1_run import _FrameGrab

        window = self.driver._window()
        self._pending.append(_FrameGrab(window, lambda result: self._guarded(lambda: self._grabbed(window, result))))

    def _grabbed(self, window, result) -> None:
        """Written here, between two slides: the next one rebuilds the scene anyway."""
        from PySide6.QtCore import QRect

        from tools.d1_run import frame_image

        off_by = time.monotonic() - self._moment
        if isinstance(result, Exception):
            raise result
        self.frames.mkdir(parents=True, exist_ok=True)
        path = self.frames / f"slide_{self.index:02d}.png"
        if not frame_image(result).copy(QRect(*_shown_box(window))).save(str(path), "PNG", 90):      # quick, still lossless
            raise OSError(f"could not write {path}")
        self.results.append({"slide": self.index, "ok": True, "file": path.name, "empty": empty_cards(window),
                             "filled": filled_cards(window),
                             "revealed_s": round(self._revealed_s, 1), "passes": self._pass, "off_by_s": round(off_by, 2),
                             "heard_after_s": round(self._music_began - self._asked, 2),
                             "seconds": round(time.monotonic() - self._slide_began, 1)})
        self._pending.clear()
        self._next_slide()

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


def next_moment(first: float, every: float, earliest: float) -> float:
    """When a moment heard at ``first`` and then once ``every`` so many seconds is next heard, not before ``earliest``."""
    import math

    return first + max(0, math.ceil((earliest - first) / every)) * every


def calm_machine(seed: int, slide: int) -> dict:
    """What System Stats shows on that slide: a computer with little to do."""
    chance = random.Random(f"{seed}:{slide}")
    total = 32 * 1024 ** 3
    return {"cpu_status": "ok", "cpu_pct": chance.uniform(6.0, 20.0),
            "ram_status": "ok", "ram_used_bytes": round(total * chance.uniform(0.35, 0.50)), "ram_total_bytes": total,
            "uptime_status": "ok", "uptime_seconds": chance.uniform(1.0, 6.0) * 3600.0,
            "network_status": "ok", "network_rx_bps": chance.uniform(40e3, 900e3), "network_tx_bps": chance.uniform(4e3, 60e3),
            "gpu_status": "ok", "gpu_load_pct": chance.uniform(8.0, 24.0), "gpu_clock_mhz": round(chance.uniform(1200, 2100)),
            "gpu_power_w": chance.uniform(60.0, 120.0)}


def lay_out_texts(texts: Path, shared: Path) -> None:
    """Put a slide's cache files in the run's own data folder, in place of the last slide's."""
    for folder, pattern in (("cache/feeds", "*.json"), ("cache/reddit", "*_posts.json")):
        for old in (shared / folder).glob(pattern):
            old.unlink()
    shutil.copytree(texts, shared, dirs_exist_ok=True, copy_function=shutil.copyfile)


def apply_slide(engine, slide: dict) -> None:
    """One slide's theme, Visualizer and arrangement into the copied profile, then the rebuild that shows them."""
    from core.settings.layout_slots import load_layout_slots_map, write_layout_slots_map
    from core.settings.visualizer_mode_registry import build_visualizer_mode_activation, resolve_effective_enabled_modes
    from core.settings.visualizer_preset_indices import resolve_preset_index_from_mapping
    from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY
    from core.settings.visualizer_runtime_preset_cycle import resolve_visualizer_runtime_preset
    from engine.displays_look import WAITING_LOAD
    from ui.appearance_selection import select_appearance

    settings = engine.settings_manager
    # What the displays show now, before the first write below: the load compares with it, and would otherwise find a slide
    # that has the last one's arrangement on screen already.
    engine.display_manager.look.hold(WAITING_LOAD)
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
    for card, own in (slide.get("cards") or {}).items():     # whose headlines the card shows on this slide
        widgets[card] = {**widgets[card], **own}
    if not hasattr(engine, "_showcase_borders"):
        engine._showcase_borders = widgets["global"].get("borders")
    # Alone on a full display the toast needs its edge, in the theme's own border colour; cards keep the profile's choice.
    widgets["global"] = {**widgets["global"], "borders": "bordered" if slide.get("wide") else engine._showcase_borders}
    slots = load_layout_slots_map(widgets)
    slots["slots"][SPARE_SLOT] = slide["layout"]
    settings.set_widgets_map(write_layout_slots_map(widgets, slots), emit_change=False)
    if not engine.display_manager.layout_slots.load(SPARE_SLOT):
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


def filled_cards(window) -> dict[str, tuple[int, int]]:
    """Per card of news, posts or followed games: how many rows it shows, and how many would fit it."""
    from widgets.steam_followed_layout import followed_news_layout

    found: dict[str, tuple[int, int]] = {}

    def told(item) -> tuple[str, int, int, int] | None:
        """The card's name, the rows it holds, those it shows and those that would fit. A card is known by the model it
        declares: the host gives its item a name of its own."""
        declares = item.metaObject().indexOfProperty
        if declares("feedModel") >= 0:
            model, fits = item.property("feedModel"), int(item.property("visibleCapacity"))
            held = int(model.property("rowCount"))
            return str(model.property("displayName")), held, min(held, fits), fits
        if declares("redditModel") >= 0:
            row = float(item.property("naturalRowHeight")) + float(item.property("baseRowSpacing"))
            shown, by_hand = int(item.property("effectiveVisibleCount")), float(item.property("cExtentH")) > 0.0
            return ("Reddit", int(item.property("heldPostCount")), shown,
                    max(1, int(float(item.property("postRailBudget")) // row)) if by_hand else shown)
        if declares("followedModel") >= 0:
            model = item.property("followedModel")
            layout = followed_news_layout(float(model.property("authoredWidth")), float(model.property("authoredHeight")), 8)
            return ("Games You Follow", int(model.property("selectedStoryCount")), int(model.property("visibleStoryCount")),
                    layout.visible_count)
        return None

    def walk(item, opacity: float) -> None:
        opacity *= item.opacity()
        if not item.isVisible() or opacity < 0.05:
            return
        card = told(item)
        if card is not None:
            name, held, shown, fits = card
            while name in found:
                name += "'"
            found[name] = (shown, shown if held > shown else fits)     # more held than shown: the card is full
        for child in item.childItems():
            walk(child, opacity)

    walk(window.contentItem(), 1.0)
    return found


def install(plan_path: str | Path, *, out: Path, driver) -> ShowcaseSession:
    session = ShowcaseSession(json.loads(Path(plan_path).read_text(encoding="utf-8")), out=out, driver=driver)
    session.install()
    return session
