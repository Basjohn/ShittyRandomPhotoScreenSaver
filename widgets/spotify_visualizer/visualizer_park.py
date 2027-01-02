"""The Visualizer's park: why it is parked, what happens to its session, and how it comes back (the pause half of
``QuickDisplayVisualizerOwner``; ``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`` decision 2).

Parked while any reason is present (``VisualizerPark.set_park_reason``). A Settings session's park is warm: the session
is kept. The displays' power and a pause end it, so nothing of it runs or is held, and the last reason's end renews it.
The renewal hands over as a failed session's replacement does, through the owner's recovery (``_begin_worker_recovery``,
``_sync_recovery``), and is never counted as a failure (``_renewing``).
"""

from __future__ import annotations

import time
from enum import Enum
from typing import Any, Callable

from core.logging.logger import get_logger
from core.shader_preparation import running
from widgets.spotify_visualizer.logical_edges import park_logical_side, unpark_logical_side

logger = get_logger(__name__)

#: Why the Visualizer's logical side may be parked (``set_park_reason``): the console displays are off, the saver is
#: paused by the user, AUTO-PAUSE or Minimize (``paused``: the pause owner's reasons other than the Settings session's,
#: ``engine.pause_owner``), a Settings session is open (``settings_session``), nothing plays and the user chose Pause for
#: that (``nothing_plays``, decision 22: this owner's own, ``VisualizerPark._judge_silence``; the pause owner never hears
#: of it), or the display is covered (named for the design's third reason; nothing sets it yet). It is parked while any
#: is present.
PARK_REASON_DISPLAY_POWER = "display_power"
PARK_REASON_PAUSED = "paused"
PARK_REASON_SETTINGS_SESSION = "settings_session"
PARK_REASON_COVERED = "covered"
PARK_REASON_NOTHING_PLAYS = "nothing_plays"
PARK_REASONS = (PARK_REASON_DISPLAY_POWER, PARK_REASON_PAUSED, PARK_REASON_SETTINGS_SESSION, PARK_REASON_COVERED,
                PARK_REASON_NOTHING_PLAYS)
#: The park reasons that also end the Visualizer's session (Pause_Controls_and_Hidden_Work.md decision 2, 6B-1, operator
#: 14 Dec): its frame stays on screen, frozen, and its session ends (``_end_session_for_park``), so it holds no capture,
#: analysis or helper process while parked; the last one's end renews it with a gentle handover (``_renew_session``).
#: The Settings session's park stays warm: the session's close renews the Visualizer with everything else.
SESSION_ENDING_PARK_REASONS = frozenset({PARK_REASON_DISPLAY_POWER, PARK_REASON_PAUSED, PARK_REASON_NOTHING_PLAYS})
#: How long nothing plays before ``nothing_plays`` is there, so a change of song or a seek never freezes. Over 41 logs of
#: everyday use (10,409 states a second apart, 111 changes of song) no player said "not playing" between two songs, and
#: the shortest stop that went on with the same song was one second.
NOTHING_PLAYS_HOLD_MS = 2000
#: How long the quiet dim takes to come (decision 22). It lifts with the fresh picture.
QUIET_DIM_S = 0.6


class ParkState(Enum):
    """Where the Visualizer is between a pause and its end (``VisualizerPark.park_state``)."""

    RUNNING = "running"
    FRAME_OWED = "frame_owed"      # parked for nothing yet: it runs until one frame is shown (``OwedFrame``)
    WARM = "warm"                  # parked, its session kept
    ENDED = "ended"                # parked, its session ended; its last frame stays on screen unless the displays are off
    RENEWING = "renewing"          # running again: the renewed session has not reached the screen yet


class OwedFrame:
    """The one frame a paused card is owed (C2, ``_owes_paused_frame``), and when it may be frozen: fully shown and,
    while music plays, with the engine's first second of sound behind it (it fades its reactivity in over that second,
    ``beat_engine._PLAY_RAMP_DURATION_S``, so a frame frozen at the reveal shows every bar flat). Judged on the
    presentations it paces, never a timer."""

    #: Seconds of analysed sound the frame waits for; the most it waits, fully shown, for a source that brings none.
    MUSIC_S = 1.2
    LIMIT_S = 4.0

    __slots__ = ("_music_from", "_shown_at", "_undrawn")

    def __init__(self) -> None:
        self._music_from: float | None = None
        self._shown_at: float | None = None
        self._undrawn: tuple[int, float] | None = None      # preparation units completed, since when

    def given_up(self, now: float, progress: int, running: bool, bound_s: float) -> bool:
        """The renderer has drawn nothing yet: whether it also prepared nothing for ``bound_s`` (the
        prepared reveal's own bound), so a window that draws nothing keeps no paused Visualizer running."""
        if self._undrawn is None or running or progress != self._undrawn[0]:
            self._undrawn = (progress, now)
        return now - self._undrawn[1] >= bound_s

    def settled(self, logical: Any, now: float, *, shown: bool) -> bool:
        """After one presentation of ``logical``; ``shown``: the card was drawn in full."""
        source = logical.source_timestamp
        if source is not None and self._music_from is None:
            self._music_from = float(source)
        if not shown:
            return False
        if self._shown_at is None:
            self._shown_at = now
        return (not logical.playing or now - self._shown_at >= self.LIMIT_S
                or source is not None and float(source) - self._music_from >= self.MUSIC_S)


class VisualizerPark:
    """The park half of ``QuickDisplayVisualizerOwner``, which owns the controller, the engine worker link and the
    recovery these methods use."""

    # Parking reasons present now (empty: running); the instance value starts empty.
    _park_reasons: frozenset = frozenset()
    # Parked for no reason; ``_apply_park``, ``_end_session_for_park`` and ``_renew_session`` own the instance value.
    _unparked = True
    # 6B-1 (decision 2): the session ended for a park and its renewal's path; ``set_park_reason`` owns the instance values.
    _session_ended = False
    _renew_on_worker = False
    # The recovery under way is a renewal, not a failure's: its deadline never turns the worker off for the run.
    _renewing = False
    # Paused with nothing of this Visualizer on screen (``_owes_paused_frame``): it runs until this frame is shown, then
    # parks for the reasons it has (``_park_on_shown_frame``).
    _park_frame_owed: "OwedFrame | None" = None
    _on_renewed: "Callable[[], None] | None" = None     # ``call_when_renewed``
    _park_edges = 0                                     # the newest warm park edge sent to the engine worker
    # Decision 22, "When Nothing Plays": Pause chosen, and the one deadline running while the hold lasts.
    _pauses_in_silence = False
    _silence_deadline: Any = None
    _stirred_at = float("-inf")                         # the newest ``stir``
    _kept_awake: frozenset = frozenset()                # who holds it awake (``keep_awake``)
    _awaits_waking: tuple = ()                          # ``when_awake``: (who, do, given up), in the order asked
    _quiet_drawn = False                                # the host draws the quiet dim (``_project_quiet``)
    _resume_blend = False                               # the composite is mixing from one frozen GPU image

    @property
    def park_state(self) -> ParkState:
        if self._session_ended:
            return ParkState.ENDED
        if not self._unparked:
            return ParkState.WARM
        if self._park_frame_owed is not None:
            return ParkState.FRAME_OWED
        return ParkState.RENEWING if self._renewing and self.renewal_waits() else ParkState.RUNNING

    def _say_whether_it_runs(self) -> None:
        running.tell(self, self._started and self._unparked and not self._retired)

    def _reasons_text(self) -> str:
        return ",".join(sorted(self._park_reasons)) or "none"

    @property
    def is_unparked(self) -> bool:
        """Whether the logical side runs: parked for no reason."""
        return self._unparked

    def set_display_power(self, on: bool) -> bool:
        """The console displays off or back on: the ``display_power`` park reason (``set_park_reason``).

        Off parks the Visualizer and ends its session as a pause does (6B-1, ``_end_session_for_park``), holding no
        frame for the return (A7-L3); once no session-ending reason is left, the session is renewed and revealed from
        hidden (``_renew_session``). Ordinary Play/Pause keeps its own owner; an activation that lands while off starts
        parked. Returns whether the state changed.
        """

        if self._retired:
            return False
        return self.set_park_reason(PARK_REASON_DISPLAY_POWER, not bool(on))

    @property
    def park_reasons(self) -> frozenset[str]:
        """The reasons the Visualizer is parked now (empty: it runs)."""
        return self._park_reasons

    def set_park_reason(self, reason: str, active: bool, *, blend_on_resume: bool = False) -> bool:
        """Add or clear one parking reason; the Visualizer is parked exactly while any reason is present.

        Reasons compose: it parks when the first is added and resumes only when the last is cleared, so closing a
        Settings session does not unpark displays that are off. The first session-ending reason
        (``SESSION_ENDING_PARK_REASONS``) also ends the session (``_end_session_for_park``, 6B-1); it stays ended while
        any reason is present (a Settings session's close renews the Visualizer with everything else) and the last
        reason's end renews it (``_renew_session``). Without one the park is warm (``_apply_park``). Adding a present
        reason or clearing an absent one changes nothing. An unknown reason is refused (``ValueError``). Whether the
        state changed.

        A paused card is visible, never empty (decision 2; C2, 16 Dec): a ``paused`` reason that finds nothing of this
        Visualizer on screen (built under the pause, or still fading in) and the displays' return under any reason let
        it run until one frame is fully shown (``OwedFrame``); it parks then, for the reasons it has. Dark displays
        cancel that. ``nothing_plays`` finds a Visualizer at work besides (a mode or preset on its way, a move to
        fullscreen): that is never cut short either, it freezes on the finished picture (``_at_work``). Settings opening
        ends the wait: nothing completes, or is stored, behind an open Settings.
        """
        if reason not in PARK_REASONS:
            raise ValueError(f"unknown Visualizer parking reason {reason!r}; known: {PARK_REASONS}")
        if self._retired:
            return False
        reasons = set(self._park_reasons)
        before = frozenset(reasons)
        reasons.add(reason) if active else reasons.discard(reason)
        reasons = frozenset(reasons)
        if reasons == before:
            return False
        if self._worker_recovery is not None:
            # The release must be the last reason. A new park before the first publication cancels its intent.
            self._worker_recovery["blend"] = blend_on_resume and not reasons and self._session_ended
        try:
            return self._take_park_reasons(reasons, settings_open=(
                active and reason == PARK_REASON_SETTINGS_SESSION and PARK_REASON_PAUSED not in reasons))
        finally:
            self._project_quiet()
            if reasons - {PARK_REASON_NOTHING_PLAYS}:
                self.give_up_waking()                 # a waking cut short: nothing of it is done at a later one

    def _take_park_reasons(self, reasons: frozenset, *, settings_open: bool) -> bool:
        """``set_park_reason``'s change of state. ``settings_open``: Settings opened just now, under no pause."""
        self._park_reasons = reasons
        dark = PARK_REASON_DISPLAY_POWER in reasons
        if self._park_frame_owed and reasons and not dark and not settings_open:
            return False                              # running: it parks for all of them at its first shown frame
        self._park_frame_owed = None
        if self._session_ended:
            if reasons:
                if dark:
                    recovery = self._worker_recovery
                    if recovery is not None and recovery["held"] is not None:
                        self._hide_in_the_dark(recovery["held"], recovery["revision"])
                    self._drop_recovery_hold()        # A7-L3: dark displays keep no frame; the return reveals
                elif self._owes_paused_frame():
                    self._park_frame_owed = OwedFrame()
                    return self._renew_session()
                self.full_display.project_overlays()  # the displays' power may have moved under the ended session
                return False
            return self._renew_session()
        if not dark and (PARK_REASON_PAUSED in reasons and self._owes_paused_frame()
                         or PARK_REASON_NOTHING_PLAYS in reasons and PARK_REASON_SETTINGS_SESSION not in reasons
                         and self._at_work()):
            self._park_frame_owed = OwedFrame()
            return self._apply_park(True)             # under a warm park it runs again; else it runs already
        if reasons & SESSION_ENDING_PARK_REASONS:
            return self._end_session_for_park()
        return self._apply_park(not reasons)

    # When nothing plays (decision 22) ---------------------------------------------------------------------------

    def pause_when_nothing_plays(self, on: bool) -> None:
        """What the user chose for "When Nothing Plays": Pause (``on``) or Idle. Said before the owner follows playback;
        Idle leaves everything here untouched."""
        self._pauses_in_silence = bool(on)
        self._judge_silence()

    def _judge_silence(self) -> None:
        """After every word from Media (``set_playing``, ``follow_playback``): playing takes ``nothing_plays`` away at
        once, silence adds it when it has lasted ``NOTHING_PLAYS_HOLD_MS``. One single-shot while that hold runs, and
        nothing at all while music plays or the reason is there."""
        if self._retired or self._controller.playing or not self._pauses_in_silence:
            self._drop_silence_deadline()
            self.set_park_reason(PARK_REASON_NOTHING_PLAYS, False)
        elif self._kept_awake:
            self._drop_silence_deadline()
        elif self._silence_deadline is None and PARK_REASON_NOTHING_PLAYS not in self._park_reasons:
            self._arm_silence_deadline(NOTHING_PLAYS_HOLD_MS)

    def _arm_silence_deadline(self, delay_ms: int) -> None:
        from core.threading.manager import ThreadManager

        self._silence_deadline = ThreadManager.single_shot(delay_ms, self._on_silence)

    def _on_silence(self) -> None:
        self._silence_deadline = None
        if (self._retired or self._retiring or self._controller.playing or self._kept_awake
                or not self._pauses_in_silence):
            return
        left_ms = NOTHING_PLAYS_HOLD_MS - (time.monotonic() - self._stirred_at) * 1000.0
        if left_ms > 1.0:
            self._arm_silence_deadline(int(left_ms) + 1)          # touched meanwhile: the hold runs from the touch
        else:
            self.set_park_reason(PARK_REASON_NOTHING_PLAYS, True)

    def _drop_silence_deadline(self) -> None:
        deadline, self._silence_deadline = self._silence_deadline, None
        if deadline is not None:
            deadline.cancel()

    def stir(self) -> None:
        """Somebody is changing what the Visualizer shows (its mode, preset, view or place). Standing still only because
        nothing plays, it runs again as after a pause, and stands still again once the change is shown and the hold has
        passed. Under any other reason, and with Idle, nothing happens."""
        if self._retired or not self._pauses_in_silence:
            return
        self._stirred_at = time.monotonic()
        if self._park_reasons == {PARK_REASON_NOTHING_PLAYS}:
            self.set_park_reason(PARK_REASON_NOTHING_PLAYS, False)
        self._judge_silence()

    def keep_awake(self, who: str, on: bool) -> None:
        """``stir`` for as long as ``who`` is at it (an open Edit, a camera key held down)."""
        kept = self._kept_awake | {who} if on else self._kept_awake - {who}
        if kept != self._kept_awake:
            self._kept_awake = kept
            self.stir()

    @property
    def returning(self) -> bool:
        """Between ``stir`` (or the music) waking it and the picture fully shown again."""
        return (self._pauses_in_silence and self._unparked and self._renewing and self._recovery_stage > 0
                and self.mode_change.phase in ("recovering", "waiting_target", "fading_in"))

    @property
    def keeps_a_request(self) -> bool:
        """It stands still because nothing plays, or has just woken from that with its held frame on screen: another mode
        or preset waits for the session that comes, and is shown with the one fade of the waking."""
        return self._session_ended and self._park_reasons == {PARK_REASON_NOTHING_PLAYS} or self.returning

    # What waits for the waking: one way in (``when_awake``), two ways out, done (``_tell_awake``) or given up with its
    # asker told (``give_up_waking``: another reason parks it, or it retires). It never freezes while something waits.

    def when_awake(self, do: Callable[[], object], *, given_up: Callable[[], object] | None = None,
                   who: str = "") -> bool:
        """``stir``, and ``do`` once the picture is fully shown again: for what only a resting Visualizer admits. False,
        and nothing kept, when it is awake already: the caller goes on at once. What waits is done in the order asked,
        as it would have been awake; ``given_up`` runs instead when the waking is cut short."""
        self.stir()
        if not self.returning or self._park_reasons - {PARK_REASON_NOTHING_PLAYS}:
            return False
        self._awaits_waking += ((who, do, given_up),)
        return True

    def _tell_awake(self) -> None:
        while self._awaits_waking and self.is_settled and self._unparked:
            (_who, do, _given_up), *rest = self._awaits_waking
            self._awaits_waking = tuple(rest)
            self._answer_waking(do)

    def give_up_waking(self, who: str | None = None) -> None:
        """Nothing that waits (or nothing of ``who``'s) will be done: each asker is told."""
        dropped = [entry for entry in self._awaits_waking if who is None or entry[0] == who]
        self._awaits_waking = tuple(entry for entry in self._awaits_waking if entry not in dropped)
        for _who, _do, given_up in dropped:
            if given_up is not None:
                self._answer_waking(given_up)

    @staticmethod
    def _answer_waking(answer: Callable[[], object]) -> None:
        try:
            answer()
        except Exception:
            logger.exception("[SPOTIFY_VIS][PAUSE] What waited for the Visualizer to wake failed")

    def reveal_duration_s(self) -> float:
        """A single crossfade uses the time of both halves. The fresh stream starts drawing immediately."""
        return self._transition_half_duration_s * (2 if self._resume_blend else 1)

    @property
    def reveal_is_paced(self) -> bool:
        """The fresh picture comes in over a dimmed or a frozen one: a slow frame stretches that, and never jumps."""
        return self._quiet_drawn or self._resume_blend

    def _project_quiet(self) -> None:
        """Keep the outgoing picture dim until the fresh one can fade in. The host's dim animation runs even
        between publications, so starting it at the first wake could brighten a still fully visible frame."""
        quiet = (self._session_ended and PARK_REASON_NOTHING_PLAYS in self._park_reasons
                 and PARK_REASON_DISPLAY_POWER not in self._park_reasons
                 or self._quiet_drawn and self._unparked and self.mode_change.phase in ("recovering", "waiting_target"))
        if quiet != self._quiet_drawn and self._host is not None:
            self._quiet_drawn = quiet
            self._host.set_visualizer_quiet(quiet, QUIET_DIM_S if quiet else self.reveal_duration_s())

    def call_when_renewed(self, callback: Callable[[], None]) -> bool:
        """Run ``callback`` once at the first presentation the renewed session paces (its held frame begins to fade out,
        or with nothing held its own first frame fades in). False when no renewal is waiting for one. The newest caller
        wins; a park or the retirement drops it, so the caller keeps a deadline of its own."""
        if self._retired or not self.renewal_waits():
            return False
        self._on_renewed = callback
        return True

    def renewal_waits(self) -> bool:
        """The session was renewed and nothing of it has reached the screen yet."""
        if self._session_ended or not self._unparked:
            return False
        recovery = self._worker_recovery
        if self.mode_change.phase == "recovering":
            return recovery is not None and recovery["started_at"] is None
        return self._recovery_stage > 0 and self.mode_change.phase == "waiting_target"

    def _owes_paused_frame(self) -> bool:
        """Whether a pause finds nothing of this Visualizer to freeze: no frame yet, or one still on its way in (the
        first appearance, a reveal). A frame on its way out is one, kept at the fade it is drawn at."""
        phase = self.mode_change.phase
        if self._sync is None or phase == "failed":
            return False
        if phase == "recovering":
            recovery = self._worker_recovery
            return recovery is None or recovery["held"] is None or bool(recovery["done"])
        return (phase in ("waiting_target", "fading_in")
                or getattr(self._controller.logical_mailbox, "last_taken", None) is None
                or self._activation_scene_fade() < 1.0)

    def _at_work(self) -> bool:
        """Whether ``nothing_plays`` finds the picture unfinished: not shown in full yet, or changing."""
        return (self._owes_paused_frame() or self.mode_change.phase in ("fading_out", "recovering")
                or self.full_display.fading)

    def _park_on_shown_frame(self) -> None:
        """The frame a pause was owed is on screen: the park it put off, for the reasons present now."""
        self._park_frame_owed = None
        logger.info("[SPOTIFY_VIS][PAUSE] First frame shown under a pause; parking reasons=%s mode=%s",
                    self._reasons_text(), self._controller.mode_id)
        if self._park_reasons & SESSION_ENDING_PARK_REASONS:
            self._end_session_for_park()
        elif self._park_reasons:
            self._apply_park(False)
        self._project_quiet()

    def _apply_park(self, on: bool) -> bool:
        """Park (``on`` False) or resume the logical side from the composed reasons; its session is kept
        (``ParkState.WARM``)."""
        if on == self._unparked:
            return False
        controller = self._controller
        self._unparked = on
        self._say_whether_it_runs()
        if not on:
            self._stop_saying_preparing()              # no presentation would end it
        self.full_display.project_overlays()
        if self._recovery_stage:
            # An engine-worker recovery in flight (on the worker, or after its fallback in process): no held frame
            # survives a park (A7-L3); the unpark re-arms its deadline.
            if not on:
                self._drop_recovery_hold()
            else:
                self._rearm_recovery_deadline()
        if not on and self._first_preparation_held:
            self._release_first_preparation()          # nothing draws while parked: no maps held for a draw
        if self._worker is not None:
            return self._set_unparked_on_worker(on)
        if not on:
            if park_logical_side(controller, engine_acquired=self._engine_acquired,
                                 clear_reader=controller.logical_mailbox.clear):
                self._engine_acquired = False
            logger.info("[SPOTIFY_VIS][PARK] Visualizer parked reasons=%s mode=%s", self._reasons_text(),
                        controller.mode_id)
            return True
        unpark_logical_side(
            controller,
            started=self._started,
            released_for_display_power=not self._engine_acquired,
            on_reacquired=self._on_engine_acquired,
        )
        logger.info("[SPOTIFY_VIS][PARK] Visualizer resumed mode=%s", controller.mode_id)
        return True

    def _on_engine_acquired(self) -> None:
        self._engine_acquired = True

    def _end_session_for_park(self) -> bool:
        """The first session-ending park reason (6B-1, Pause_Controls_and_Hidden_Work.md decision 2, operator 14 Dec:
        "the visualizer is visible but frozen during pause and does not take up memory"): the frame on screen stays,
        frozen, and the session ends.

        The session is replaced as a failed one is, with the replacement deferred to the renewal and never counted as a
        failure: the frame on screen is held (the newest one taken, at the fade it is drawn at; nothing while the
        displays are off, A7-L3) and the recovery phase begins (``_begin_worker_recovery``: no activation is admitted,
        its deadline is inert while parked). On the engine worker the session's stop is sent and its reader closed (its
        lease released: the helper retires once no lease is left); in process the logical side parks, the engine's
        reference is released and its session ended (``BeatEngine.end_session``: the next frame is analysed cold, never
        from samples kept from before the pause, R-290). A request still fading out never committed: it is dropped,
        as at a failure. Whether the state changed (always: the first ending reason parks or ends the session)."""
        controller = self._controller
        was_running = self._unparked
        self._on_renewed = None
        link, self._worker = self._worker, None
        self._session_ended = True
        # Also a session never opened: configured while the displays are off (``configure``'s ``open_session``).
        self._renew_on_worker = self._renew_on_worker or link is not None
        self.mode_change.drop_uncommitted()           # the outgoing activation is the one renewed
        # The frame stays on screen, frozen, unless the displays went dark (A7-L3); also under a warm park (the
        # Settings session's), whose frame is shown though ``_unparked`` is already False.
        on_screen = PARK_REASON_DISPLAY_POWER not in self._park_reasons
        if on_screen:
            self._hold_for_recovery(link.mailbox if link is not None else controller.logical_mailbox,
                                    on_screen=True)
            recovery = self._worker_recovery
            if recovery is not None and recovery["held"] is not None and not recovery["done"]:
                # A recovery fading its held frame out: at the renewal the fade goes on from the fade drawn now,
                # its clock restarting on the new session's first publication (never a jump to hidden).
                recovery["fade_from"] = float(self.mode_change.fade)
                recovery["started_at"] = None
        else:
            recovery = self._worker_recovery
            shown = (recovery["held"] if recovery is not None
                     else getattr(link.mailbox if link is not None else controller.logical_mailbox, "last_taken", None))
            if shown is not None:
                self._hide_in_the_dark(shown, max(int(shown.revision), recovery["revision"] if recovery else 0))
            elif self._sync is not None:
                self._stand_empty_in_the_dark()
            self._drop_recovery_hold()                # a recovery's held frame too (A7-L3)
        self._begin_worker_recovery(on_screen=on_screen)
        if self._worker_recovery is not None:
            # A renewal always reveals (fade in), also with nothing held: the displays were off, or this owner was
            # built parked and never drew.
            self._worker_recovery["reveal"] = True
        if link is not None:
            link.retire()
            self._release_frame_completion()          # the session's reflected wallpaper goes with it (A8-L1)
        elif was_running and not self._renew_on_worker:        # in process (a session never opened has no logical side here)
            if park_logical_side(controller, engine_acquired=self._engine_acquired,
                                 clear_reader=controller.logical_mailbox.clear):
                self._engine_acquired = False
        if link is None:
            if controller.engine is not None:
                controller.engine.end_session()
        self._unparked = False
        self._say_whether_it_runs()
        self._stop_saying_preparing()
        self.full_display.project_overlays()
        if self._first_preparation_held:
            self._release_first_preparation()          # nothing draws while parked: no maps held for a draw
        logger.info("[SPOTIFY_VIS][PAUSE] Visualizer session ended for the park reasons=%s held=%s mode=%s%s",
                    self._reasons_text(),
                    self._worker_recovery is not None and self._worker_recovery["held"] is not None,
                    controller.mode_id, " (engine worker)" if self._renew_on_worker else "")
        return True

    def _renew_session(self) -> bool:
        """The last park reason's end after a session-ending one (6B-1): the Visualizer rebuilds on a fresh session
        through the recovery's handover (``_sync_recovery``, ``_finish_worker_recovery``). An eligible same-view Vulkan
        resume blends from the frozen image. Otherwise the held frame fades out and the new session fades in. With
        nothing held (the displays were off) it is revealed from hidden. On the engine worker a new session is
        configured and, if this owner started, started, as a failed session's replacement is (the helper is spawned
        again; a configure that fails falls back in process as a failed replacement's does); in process the logical
        side unparks with the engine reacquired, cold since ``end_session``, and the engine's new identity is
        revealed. Whether the state changed (always)."""
        from widgets.spotify_visualizer import engine_worker_link as link_module

        controller = self._controller
        on_worker, self._renew_on_worker = self._renew_on_worker, False
        self._session_ended = False
        self._unparked = True
        self._say_whether_it_runs()
        self.full_display.project_overlays()
        if self._worker_recovery is None and self._sync is not None and self.mode_change.phase != "failed":
            self._begin_worker_recovery()             # none began at the session's end (a phase that had none then)
        else:
            self._rearm_recovery_deadline()           # the recovery's deadline runs from the renewal
        # A renewal is no failure: a helper slow to come back (its spawn waits for the old helper's retirement), or a
        # session that cannot be opened, falls back in process for this activation only, never turning the worker off
        # for the run.
        self._renewing = True
        if self._configured:
            # A card that has not drawn yet (built parked or dark) has its maps made on the pool while the helper
            # starts; the park dropped the first request, and the first draw then decoded them on this thread (156 ms,
            # 15 Dec). Nothing is made again for a card that holds them.
            self._prepare_first_mode()
        logger.info("[SPOTIFY_VIS][PAUSE] Visualizer session renewing mode=%s%s", controller.mode_id,
                    " (engine worker)" if on_worker else "")
        if on_worker and link_module.worker_disabled_for_run():
            self._fall_back_in_process("renewal: the engine worker is off for this run", count_for_run=False)
            return True
        if on_worker:
            try:
                self._replace_engine_worker_session()
            except Exception as exc:
                self._fall_back_in_process(f"renewal failed: {exc}", count_for_run=False)
            return True
        engine = unpark_logical_side(
            controller,
            started=self._started,
            released_for_display_power=not self._engine_acquired,
            on_reacquired=self._on_engine_acquired,
        )
        if engine is not None:
            engine.set_playback_state(bool(controller.playing))   # Media's state, carried through the pause
        recovery = self._worker_recovery
        if recovery is not None:
            # The engine's new activation (``end_session``). An owner bound before it had an engine (never configured)
            # ended no analysis: it reveals the identity it is bound to.
            bound = self._render_identity
            recovery["identity"] = (
                self.engine_identity() if controller.engine is not None
                else (bound.engine_generation, bound.activation_id) if bound is not None else None)
            if recovery["done"] and recovery["identity"] is not None:
                self._finish_worker_recovery(self.now())
        return True

    def _set_unparked_on_worker(self, on: bool) -> bool:
        """The warm park, or its end, sent to the engine worker and never awaited (its session's display power): the
        session parks (cadence, capture) or resumes warm. The park's reply follows the worker's last pre-park publish, so
        the reader drops its unread frame then, never before it (checkpoint audit 6, A6-L8), and no pre-park frame is
        presented hours later. Logged on the reply (A7-L5). Only the newest edge's reply acts (A8-L3): after a park then
        its end, the park's reply must not drop a frame published since. (A recovery's held frame and deadline:
        ``_apply_park``.)"""
        controller = self._controller
        link = self._worker
        self._park_edges += 1
        edge = self._park_edges

        def applied(_reply: dict, _link: Any = link, _edge: int = edge) -> None:
            if _link is not self._worker or _edge != self._park_edges:
                return                                # a newer display-power edge was sent: its reply settles it
            if not on:
                controller.logical_mailbox.clear()
            logger.info("[SPOTIFY_VIS][PARK] Visualizer %s reasons=%s mode=%s (engine worker)",
                        "resumed" if on else "parked", self._reasons_text(), controller.mode_id)

        try:
            link.set_display_power(on, on_reply=applied)
        except Exception as exc:
            self._on_engine_worker_failed(f"display power: {exc}")
        return True

    def _hide_in_the_dark(self, shown: Any, revision: int) -> None:
        """The displays went off (C7): the frame on screen is presented once more, hidden, where nobody can see it go.
        Left as it was drawn, the return showed it frozen until the renewed session's first frame cut it to nothing
        before its own fade in."""
        if self.mode_change.fade <= 0.0 and not self._resume_blend:
            return                                    # hidden already (a mode change, a reveal that had not begun)
        self._resume_blend = False
        self.mode_change.fade = 0.0
        try:
            self._present_held(shown, int(revision) + 1)
        except Exception:
            logger.exception("[SPOTIFY_VIS][PARK] Could not hide the parked frame")
