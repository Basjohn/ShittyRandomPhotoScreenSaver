from __future__ import annotations

import random
import threading
from collections import Counter
from types import SimpleNamespace

from engine.screensaver_engine import RandomTransitionHistory, ScreensaverEngine
from core.threading.refresh_transition_gate import RefreshTransitionGate
from rendering.quick.transitions.request_resolution import RandomTransitionSelection
from rendering.transition_registry import get_transition_setting_names


def _admission_engine_stub(engine: SimpleNamespace) -> SimpleNamespace:
    """Supply the real generation/transition admission seams to surgical engine stubs.

    Tests deliberately call unbound ScreensaverEngine methods, so their stubs
    must model the owned gate and generation identity too. Never make production
    image admission silently optional merely to support these lightweight tests.
    """
    engine._display_selection_suspended = lambda: False
    # Startup RSS IO gate (a202ba75): no source IO is pending in these stubs.
    engine._rss_startup_image_pending = lambda: False
    engine._runtime_generation = 16
    engine._terminal_shutdown_requested = False
    engine._refresh_transition_gate = RefreshTransitionGate(16)
    engine._capture_runtime_identity = lambda: (
        engine._runtime_generation, getattr(engine, "display_manager", None)
    )
    return engine


class _FakeSettingsManager:
    def __init__(self, *, transitions: dict, hw_accel: bool = True) -> None:
        self._transitions = dict(transitions)
        self._display = {"hw_accel": hw_accel}
        self.set_keys: list[str] = []
        self.save_calls = 0

    def get(self, key: str, default=None):
        if key == "transitions":
            return self._transitions
        if key == "display.hw_accel":
            return self._display.get("hw_accel", default)

        current = None
        if key.startswith("transitions."):
            current = self._transitions
            parts = key.split(".")[1:]
        elif key.startswith("display."):
            current = self._display
            parts = key.split(".")[1:]
        else:
            return default

        for part in parts:
            if not isinstance(current, dict) or part not in current:
                return default
            current = current[part]
        return current

    def get_bool(self, key: str) -> bool:
        return bool(self.get(key, False))

    def set(self, key: str, value) -> None:
        self.set_keys.append(key)
        if key == "transitions":
            self._transitions = dict(value)
            return
        if key.startswith("transitions."):
            current = self._transitions
            parts = key.split(".")[1:]
        elif key.startswith("display."):
            current = self._display
            parts = key.split(".")[1:]
        else:
            return

        for part in parts[:-1]:
            next_node = current.get(part)
            if not isinstance(next_node, dict):
                next_node = {}
                current[part] = next_node
            current = next_node
        current[parts[-1]] = value

    def save(self) -> None:
        self.save_calls += 1


class _DisplayManagerStub:
    def __init__(self) -> None:
        self.selections: list[RandomTransitionSelection | None] = []

    def set_random_transition_selection(self, selection) -> None:
        self.selections.append(selection)


class _EngineStub:
    _prepare_random_transition_if_needed = ScreensaverEngine._prepare_random_transition_if_needed
    _publish_random_transition_selection = ScreensaverEngine._publish_random_transition_selection

    def __init__(self, settings: _FakeSettingsManager) -> None:
        self.settings_manager = settings
        self.display_manager = _DisplayManagerStub()
        self._random_transition_history = RandomTransitionHistory()


def _run_random_transition_prepare(
    settings: _FakeSettingsManager,
    engine: _EngineStub | None = None,
) -> str:
    # The engine consumes the resolved transition through the return value
    # (screensaver_engine.py). When an empty effective pool normalizes out of
    # Random, the manual type is returned directly, so the return value is the
    # canonical result across all paths (random selection, normalized manual
    # type, fail-closed None).
    engine = engine if engine is not None else _EngineStub(settings)
    return engine._prepare_random_transition_if_needed()


def test_random_transition_pool_can_select_burn_when_hw_accel_enabled() -> None:
    # Exhaustive: every registered transition is named, so one added later
    # (pooled by default) cannot leak into this single-member pool.
    transitions = {
        "type": "Random",
        "random_always": True,
        "pool": {name: name == "Burn" for name in get_transition_setting_names()},
    }
    settings = _FakeSettingsManager(transitions=transitions, hw_accel=True)
    engine = _EngineStub(settings)

    choice = _run_random_transition_prepare(settings, engine)

    assert choice == "Burn"
    assert engine._random_transition_history.last_choice == "Burn"
    assert engine.display_manager.selections == [RandomTransitionSelection("Burn")]


def test_random_rotation_never_writes_settings_or_authored_directions() -> None:
    """TX-02: Random rotation is session memory, not a Settings round-trip."""

    transitions = {
        "type": "Crossfade",
        "random_always": True,
        "pool": {name: name in {"Slide", "Wipe"} for name in get_transition_setting_names()},
        "activation": {name: True for name in get_transition_setting_names()},
        "slide": {"direction": "Right to Left"},
        "wipe": {"direction": "Bottom to Top"},
    }
    settings = _FakeSettingsManager(transitions=transitions, hw_accel=True)
    engine = _EngineStub(settings)

    rng_state = random.getstate()
    random.seed(99)
    try:
        choices = [_run_random_transition_prepare(settings, engine) for _ in range(400)]
    finally:
        random.setstate(rng_state)

    assert settings.set_keys == []
    assert settings.save_calls == 0
    assert settings.get("transitions.slide.direction") == "Right to Left"
    assert settings.get("transitions.wipe.direction") == "Bottom to Top"
    assert "random_choice" not in settings.get("transitions")

    selections = engine.display_manager.selections
    assert [selection.transition_name for selection in selections] == choices
    assert all(selection.direction is not None for selection in selections)
    # Transition and per-transition direction anti-repeat both survive the move
    # from persisted history into session memory.
    assert all(a != b for a, b in zip(choices, choices[1:]))
    for name in ("Slide", "Wipe"):
        directions = [s.direction for s in selections if s.transition_name == name]
        assert len(set(directions)) > 2
        assert all(a != b for a, b in zip(directions, directions[1:]))


def test_random_transition_distribution_is_approximately_uniform_for_enabled_pool() -> None:
    expected_types = set(get_transition_setting_names())
    # Membership is registry-owned: newly registered transitions automatically join
    # the uniformity bar instead of requiring ceremonial test-list maintenance.
    transitions = {
        "type": "Random",
        "random_always": True,
        "pool": {name: name in expected_types for name in get_transition_setting_names()},
        "activation": {name: True for name in get_transition_setting_names()},
    }
    settings = _FakeSettingsManager(transitions=transitions, hw_accel=True)

    rng_state = random.getstate()
    random.seed(1337)
    try:
        draws = 12000
        counts: Counter[str] = Counter()
        for _ in range(draws):
            choice = _run_random_transition_prepare(settings)
            counts[choice] += 1
    finally:
        random.setstate(rng_state)

    assert set(counts) == expected_types

    expected = draws / len(expected_types)
    lower = expected * 0.88
    upper = expected * 1.12
    for transition_name in expected_types:
        assert lower <= counts[transition_name] <= upper, (
            transition_name,
            counts[transition_name],
            lower,
            upper,
        )


def test_deactivated_transition_is_excluded_from_random_pool() -> None:
    # Every transition is a pool member, but Burn is deactivated, so it must
    # never be chosen while every other activated transition still can be.
    transitions = {
        "type": "Random",
        "random_always": True,
        "pool": {name: True for name in get_transition_setting_names()},
        "activation": {
            **{name: True for name in get_transition_setting_names()},
            "Burn": False,
        },
    }
    settings = _FakeSettingsManager(transitions=transitions, hw_accel=True)

    rng_state = random.getstate()
    random.seed(2024)
    try:
        choices = {_run_random_transition_prepare(settings) for _ in range(4000)}
    finally:
        random.setstate(rng_state)

    assert "Burn" not in choices
    # Other activated transitions are still reachable.
    assert "Crossfade" in choices
    assert "Particle" in choices


def test_empty_effective_pool_normalizes_to_manual_activated_transition() -> None:
    # A saved Random pool with no activated members is canonicalized out of
    # Random mode before selection. Saved membership remains intact, while the
    # manual type becomes one activated transition rather than silently running
    # the deactivated pooled member.
    pool = {name: False for name in get_transition_setting_names()}
    pool["Burn"] = True
    activation = {name: True for name in get_transition_setting_names()}
    activation["Burn"] = False
    transitions = {
        "type": "Random",
        "random_always": True,
        "pool": pool,
        "activation": activation,
    }
    settings = _FakeSettingsManager(transitions=transitions, hw_accel=True)

    choice = _run_random_transition_prepare(settings)

    assert choice != "Burn"
    assert settings.get("transitions.random_always") is False
    assert settings.get("transitions.pool.Burn") is True
    assert settings.get(f"transitions.activation.{choice}") is True


def test_engine_random_fails_closed_when_pool_hw_unavailable() -> None:
    # Random on; the only activated pool member (Burn) is hw-required and hw is
    # off; Crossfade is activated + hw-safe but NOT a pool member. Random must
    # fail closed — never escape the saved pool into the out-of-pool Crossfade.
    pool = {name: False for name in get_transition_setting_names()}
    pool["Burn"] = True
    transitions = {
        "type": "Crossfade",
        "random_always": True,
        "pool": pool,
        "activation": {},
    }
    settings = _FakeSettingsManager(transitions=transitions, hw_accel=False)
    choice = _run_random_transition_prepare(settings)
    assert choice is None  # no out-of-pool substitution; fail closed
    # Saved pool membership is unchanged.
    assert settings.get("transitions.pool")["Burn"] is True
    assert settings.get("transitions.pool")["Crossfade"] is False


def test_rotation_timer_does_not_prepare_random_choice_twice() -> None:
    calls = {"show": 0, "prepare": 0}

    def _show_next_image(*, origin="unspecified"):
        calls["show"] += 1
        return True

    def _prepare_random_transition_if_needed():
        calls["prepare"] += 1

    engine = SimpleNamespace(
        _show_next_image=_show_next_image,
        _has_active_image_change_work=lambda: False,
        _prepare_random_transition_if_needed=_prepare_random_transition_if_needed,
    )

    ScreensaverEngine._on_rotation_timer(engine)

    assert calls == {"show": 1, "prepare": 0}


def test_rotation_timer_coalesces_before_image_acquisition_when_transition_busy() -> None:
    calls = {"show": 0}
    engine = SimpleNamespace(
        _has_active_image_change_work=lambda: True,
        _show_next_image=lambda: calls.__setitem__("show", calls["show"] + 1),
    )

    ScreensaverEngine._on_rotation_timer(engine)

    assert calls["show"] == 0


def test_manual_next_rebases_only_after_request_is_accepted() -> None:
    calls = {"show": 0, "rebase": []}
    accepted = [False, True]
    engine = SimpleNamespace(
        _show_next_image=lambda *, origin="unspecified": (
            calls.__setitem__("show", calls["show"] + 1),
            accepted.pop(0),
        )[1],
        _rebase_rotation_timer=lambda *, reason: calls["rebase"].append(reason),
    )

    ScreensaverEngine._on_next_requested(engine)
    ScreensaverEngine._on_next_requested(engine)

    assert calls["show"] == 2
    assert calls["rebase"] == ["manual_next"]


def test_manual_previous_rebases_after_fallback_request_is_accepted() -> None:
    calls = {"previous": 0, "rebase": [], "clear": 0}

    class _Queue:
        def previous(self):
            calls["previous"] += 1

    engine = SimpleNamespace(
        image_queue=_Queue(),
        _display_image_history=[],
        _try_begin_image_change_work=lambda **_kwargs: True,
        _show_current_image=lambda: True,
        _rebase_rotation_timer=lambda *, reason: calls["rebase"].append(reason),
        _clear_unaccepted_image_change_work=lambda: calls.__setitem__(
            "clear",
            calls["clear"] + 1,
        ),
    )

    _admission_engine_stub(engine)
    ScreensaverEngine._on_previous_requested(engine)

    assert calls["previous"] == 1
    assert calls["rebase"] == ["manual_previous"]
    assert calls["clear"] == 0


def test_manual_previous_claims_work_before_queue_or_async_submission() -> None:
    events = []

    class _Queue:
        def previous(self):
            events.append("queue_previous")

    engine = SimpleNamespace(
        image_queue=_Queue(),
        _display_image_history=[{0: object()}],
        _current_image=None,
        _try_begin_image_change_work=lambda **_kwargs: events.append("claim") or True,
        _show_images_for_displays=lambda _metas: events.append("submit") or True,
        _rebase_rotation_timer=lambda *, reason: events.append(reason),
        _clear_unaccepted_image_change_work=lambda: events.append("clear"),
    )

    _admission_engine_stub(engine)
    ScreensaverEngine._on_previous_requested(engine)

    assert events == [
        "claim",
        "queue_previous",
        "submit",
        "manual_previous",
    ]


def test_manual_previous_releases_owner_and_does_not_rebase_rejected_submission() -> None:
    calls = {"rebase": [], "clear": 0}

    class _Queue:
        def previous(self):
            return None

    engine = SimpleNamespace(
        image_queue=_Queue(),
        _display_image_history=[{0: object()}],
        _current_image=None,
        _try_begin_image_change_work=lambda **_kwargs: True,
        _show_images_for_displays=lambda _metas: False,
        _rebase_rotation_timer=lambda *, reason: calls["rebase"].append(reason),
        _clear_unaccepted_image_change_work=lambda: calls.__setitem__(
            "clear",
            calls["clear"] + 1,
        ),
    )

    _admission_engine_stub(engine)
    ScreensaverEngine._on_previous_requested(engine)

    assert calls["rebase"] == []
    assert calls["clear"] == 1


def test_show_images_for_displays_propagates_async_submission_rejection(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        "engine.image_pipeline.load_and_display_image_async_with_metas",
        lambda _engine, _metas: False,
    )
    engine = SimpleNamespace(
        display_manager=object(),
        thread_manager=object(),
        _image_ban_store=None,  # zero-ban production admission path
    )

    assert ScreensaverEngine._show_images_for_displays(
        engine,
        {0: object()},
    ) is False


def test_previous_work_claim_is_visible_to_rotation_timer() -> None:
    pending = []
    display_manager = SimpleNamespace(
        set_transition_work_pending=lambda value: pending.append(value),
        has_transition_work_pending=lambda: bool(pending and pending[-1]),
    )
    engine = SimpleNamespace(
        _loading_lock=threading.Lock(),
        _loading_in_progress=False,
        display_manager=display_manager,
    )

    _admission_engine_stub(engine)
    assert ScreensaverEngine._try_begin_image_change_work(engine) is True
    assert engine._refresh_transition_gate.snapshot[0] is True
    assert engine._loading_in_progress is True
    assert pending == [True]
    assert ScreensaverEngine._has_active_image_change_work(engine) is True


def test_rotation_rebase_never_starts_an_inactive_timer() -> None:
    class _Timer:
        def __init__(self, active):
            self.active = active
            self.start_calls = 0

        def isActive(self):
            return self.active

        def interval(self):
            return 40000

        def start(self):
            self.start_calls += 1

    inactive = _Timer(False)
    active = _Timer(True)

    assert ScreensaverEngine._rebase_rotation_timer(
        SimpleNamespace(_rotation_timer=inactive),
        reason="inactive",
    ) is False
    assert ScreensaverEngine._rebase_rotation_timer(
        SimpleNamespace(_rotation_timer=active),
        reason="active",
    ) is True
    assert inactive.start_calls == 0
    assert active.start_calls == 1


def test_show_next_image_does_not_prepare_random_choice_without_runtime_targets() -> None:
    calls = {"prepare": 0}

    engine = SimpleNamespace(
        image_queue=None,
        display_manager=None,
        _display_selection_suspended=lambda: False,
        _rss_startup_image_pending=lambda: False,
        _prepare_random_transition_if_needed=lambda: calls.__setitem__("prepare", calls["prepare"] + 1),
    )

    assert ScreensaverEngine._show_next_image(engine) is False
    assert calls["prepare"] == 0


def test_empty_queue_result_releases_opened_batch_and_shows_nothing() -> None:
    # The image-change transaction is opened (pending True) and the batch
    # transition is resolved *before* queue selection by design. When the queue
    # then yields no image, the opened batch must be released (pending cleared to
    # False) and no image may be loaded/displayed — the ownership must never leak.
    calls = {"prepare": 0, "load": 0, "pending": [], "said": 0}
    lock = threading.Lock()

    class _Queue:
        def next(self):
            return None

    display_manager = SimpleNamespace(
        set_transition_work_pending=lambda value: calls["pending"].append(value),
        has_transition_work_pending=lambda: False,
        has_admissible_transition_for_open_batch=lambda: True,
    )
    engine = SimpleNamespace(
        image_queue=_Queue(),
        display_manager=display_manager,
        _loading_lock=lock,
        _loading_in_progress=False,
        _prepare_random_transition_if_needed=lambda: calls.__setitem__("prepare", calls["prepare"] + 1),
        _load_and_display_image_async=lambda _image_meta, *, perf_trace=None: calls.__setitem__("load", calls["load"] + 1) or True,
        thread_manager=object(),
        _process_supervisor=SimpleNamespace(is_running=lambda _worker: True),
        _current_image=None,
        _end_replacement_watchdog=lambda _reason: None,
    )
    display_manager.picture_notice = SimpleNamespace(say_why=lambda _engine: calls.__setitem__("said", calls["said"] + 1))
    # Exercise the real image-change admission gate (it marks the batch pending
    # True through the current transition-work contract) rather than stubbing it.
    _admission_engine_stub(engine)
    engine._try_begin_image_change_work = (
        lambda **kwargs: ScreensaverEngine._try_begin_image_change_work(engine, **kwargs)
    )

    assert ScreensaverEngine._show_next_image(engine) is False
    # Transition is resolved batch-first (image-independent), then the empty queue
    # releases the opened batch without loading/displaying anything.
    assert calls["prepare"] == 1
    assert calls["load"] == 0
    assert calls["pending"] == [True, False]
    assert calls["said"] == 1                   # the displays say why (``engine.picture_notice``)
    assert engine._refresh_transition_gate.snapshot[0] is False
    assert engine._current_image is None


def test_show_next_image_prepares_random_choice_once_for_accepted_image_batch() -> None:
    calls = {"prepare": 0, "load": 0, "pending": []}
    lock = threading.Lock()
    image_meta = SimpleNamespace(local_path="accepted-image.jpg", url=None)

    class _Queue:
        def next(self):
            return image_meta

    display_manager = SimpleNamespace(
        set_transition_work_pending=lambda value: calls["pending"].append(value),
        has_transition_work_pending=lambda: False,
        has_admissible_transition_for_open_batch=lambda: True,
    )
    engine = SimpleNamespace(
        image_queue=_Queue(),
        display_manager=display_manager,
        _loading_lock=lock,
        _loading_in_progress=False,
        _prepare_random_transition_if_needed=lambda: calls.__setitem__("prepare", calls["prepare"] + 1),
        _load_and_display_image_async=lambda _image_meta, *, perf_trace=None: calls.__setitem__("load", calls["load"] + 1) or True,
        thread_manager=object(),
        _process_supervisor=SimpleNamespace(is_running=lambda _worker: True),
        _current_image=None,
    )
    # Exercise the real image-change admission gate (it marks the batch pending
    # True through the current transition-work contract) rather than stubbing it.
    _admission_engine_stub(engine)
    engine._try_begin_image_change_work = (
        lambda **kwargs: ScreensaverEngine._try_begin_image_change_work(engine, **kwargs)
    )

    assert ScreensaverEngine._show_next_image(engine) is True
    assert calls["prepare"] == 1
    assert calls["load"] == 1
    assert calls["pending"] == [True]
    assert engine._refresh_transition_gate.snapshot[0] is True
    assert engine._current_image is image_meta
