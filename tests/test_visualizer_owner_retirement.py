"""DisplayManager CUSTOM Edit retirement must detach both visualizer owner authorities."""

from __future__ import annotations

from tests._display_manager_doubles import bare_display_manager


class _Owner:
    place = property(lambda self: self)                 # it stands in for its own place too

    def __init__(self, *, joins: bool = True) -> None:
        self.is_retired = False
        self.ordinary_host = None
        self.joins = joins
        self.retire_calls = 0

    def retire(self) -> bool:
        self.retire_calls += 1
        if self.joins:
            self.is_retired = True
        return self.is_retired


class _Presenter:
    def __init__(self) -> None:
        self.layout_observer = object()
        self.stack_obstacles = object()

    def set_layout_observer(self, value) -> None:
        self.layout_observer = value

    def set_external_stack_obstacles(self, value) -> None:
        self.stack_obstacles = value


class _Host:
    def __init__(self) -> None:
        self.input = object()
        self.discard_calls = 0

    def clear_visualizer_input(self) -> None:
        self.input = None

    def discard_unowned_visualizer_admission(self) -> None:
        self.discard_calls += 1


class _Display:
    def __init__(self, owner: _Owner) -> None:
        self.presenter = _Presenter()
        self.runtime = _Host()
        self.visualizer_owner = owner
        self.detach_calls = 0

    def detach_visualizer_owner(self, owner) -> bool:
        assert self.visualizer_owner is owner
        self.detach_calls += 1
        self.visualizer_owner = None
        return True


# _Owner, _Presenter, _Host and _Display stay hand-built on purpose: they count retire/detach/discard calls and
# model an owner whose retirement does not join, which the shared read-surface doubles do not.
def _Manager(display: _Display, owner: _Owner):
    manager = bare_display_manager(
        _retired=False, visualizer_on=display, visualizer=owner,
        disconnect_calls=0, release_calls=0,
        context_menus=dict(refresh_all=lambda: None),
    )

    def _release_now_playing_media() -> None:
        manager.disconnect_calls += 1

    def _save_view() -> None:
        # Route release saves a held orbit exactly once, while still admitted.
        assert manager.visualizer_admission.visualizer is not None
        manager.release_calls += 1

    manager.expanded_overlays.release_media = _release_now_playing_media
    manager.visualizer_view.save = _save_view
    manager.visualizer_view.publish_admission = lambda: None
    return manager


def test_edit_disable_retires_and_detaches_both_owner_authorities():
    owner = _Owner()
    display = _Display(owner)
    manager = _Manager(display, owner)
    assert manager.visualizer_admission.leave() is True
    assert owner.retire_calls == 1
    assert display.visualizer_owner is None
    assert display.detach_calls == 1
    assert manager.visualizer_admission.visualizer is None
    assert manager.visualizer_admission.display is None
    assert manager.release_calls == 1
    assert display.runtime.input is None and display.runtime.discard_calls == 1


def test_edit_disable_keeps_owner_attached_when_logical_retirement_does_not_join():
    owner = _Owner(joins=False)
    display = _Display(owner)
    manager = _Manager(display, owner)
    assert manager.visualizer_admission.leave() is False
    assert owner.retire_calls == 1
    assert manager.visualizer_admission.visualizer is owner
    assert manager.visualizer_admission.display is display
    assert display.visualizer_owner is owner
    assert manager.release_calls == 0
    assert display.detach_calls == 0


def test_edit_disable_retirement_exception_preserves_owner_for_retry():
    owner = _Owner()
    display = _Display(owner)
    manager = _Manager(display, owner)
    def raises():
        raise RuntimeError('failed join')
    owner.retire = raises
    assert manager.visualizer_admission.leave() is False
    assert manager.visualizer_admission.visualizer is owner
    assert display.visualizer_owner is owner
    owner.retire = lambda: setattr(owner, 'is_retired', True)
    assert manager.visualizer_admission.leave() is True
    assert manager.visualizer_admission.visualizer is None
    assert display.visualizer_owner is None
