"""The change of the Visualizer's mode and preset (``engine/visualizer_change.py``) and the preparing of the next one
(``engine/visualizer_next_steps.py``): what each accepts, refuses, stores and tells. Every case here stands for a break
that no other test noticed (audit of 28 Dec 2026)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

import engine.visualizer_change as change_module
from core.settings.visualizer_mode_registry import build_visualizer_mode_activation
from tests._display_manager_doubles import WidgetsStore, bare_display_manager

MODES = ("spectrum", "bubble", "oscilloscope")


class _Owner:
    is_retired = False

    def __init__(self, mode="spectrum") -> None:
        self.place = SimpleNamespace(older_entry=None, ordinary_host=None)
        self.controller = SimpleNamespace(mode_id=mode)
        self.asked: list[tuple[str, dict]] = []

    mode_change = property(lambda self: self)

    def request_mode(self, target, **kwargs):
        self.asked.append((target, kwargs))
        return True

    request_preset = request_mode

    def keep_awake(self, *_who) -> None:
        pass


class _Settings(WidgetsStore):
    """``said``: what a change stored, and in what order."""

    def __init__(self) -> None:
        super().__init__({"spotify_visualizer": {"mode": "spectrum",
                                                 "mode_activation": build_visualizer_mode_activation(MODES)}})
        self.said: list = []

    def set(self, key, value):
        self.said.append(("set", key, value))
        super().set(key, value)

    def save(self):
        self.said.append(("save",))

    def set_widgets_map(self, widgets, **kwargs):
        self.said.append(("widgets", kwargs))
        super().set_widgets_map(widgets, **kwargs)

    def replace_visualizer_runtime_preset_state(self, config, custom):
        self.said.append(("preset", config, custom))
        super().set("widgets.spotify_visualizer", config)


@pytest.fixture
def rig(qt_app, monkeypatch):
    monkeypatch.setattr(change_module, "prepare_upscalers_for", lambda _section: None)
    told: list[str] = []

    def says(name):
        return lambda *_args, **_kwargs: told.append(name)

    owner, settings = _Owner(), _Settings()
    manager = bare_display_manager(
        visualizer=owner, settings_manager=settings,
        context_menus={"refresh_all": says("menus")},
        visualizer_view={"publish_admission": says("admission"), "drop_unsaved": says("view"), "finish": says("finish")},
        visualizer_edit_frame={"refresh": says("frame")}, visualizer_next_steps={"prepare": says("next")},
        expanded_overlays={"announce_preset": says("name")})
    return SimpleNamespace(manager=manager, owner=owner, settings=settings, told=told, change=manager.visualizer_change)


def _coordinator(told, **more):
    return SimpleNamespace(mode_activated=lambda: told.append("expanded"), generation_ready=lambda: told.append("ready"),
                           mode_requested=lambda target, forward: told.append(("asked", target)) or forward(), **more)


# The mode ----------------------------------------------------------------------------------------------------------------
def test_a_mode_this_run_cannot_have_is_refused(rig, monkeypatch):
    import core.settings.visualizer_mode_registry as registry

    monkeypatch.setattr(registry, "mode_unmet_reason", lambda mode: "needs a card" if mode == "bubble" else "")
    assert rig.change.request_mode("bubble") is False and rig.owner.asked == []
    assert rig.change.request_mode("oscilloscope") is True


def test_a_direct_move_that_does_not_end_keeps_the_mode(rig, monkeypatch):
    import core.settings.visualizer_mode_registry as registry

    monkeypatch.setattr(registry, "get_visualizer_layout_profile", str)
    edit = SimpleNamespace(is_direct=True, is_active=True, finish_direct_visualizer_gesture=lambda: rig.told.append("direct move ended"))
    rig.manager._quick_custom_layout_owner = edit
    assert rig.change.request_mode("bubble") is False and rig.owner.asked == [] and rig.told == ["direct move ended"]
    edit.is_active = False
    assert rig.change.request_mode("bubble") is True


def test_an_observer_that_fails_does_not_undo_a_completed_change(rig):
    def observer(_mode):
        raise RuntimeError("the experiment's own")

    assert rig.change.request_mode("bubble", completion_observer=observer)
    rig.owner.asked[0][1]["on_complete"]("bubble")
    assert ("set", "widgets.spotify_visualizer.mode", "bubble") in rig.settings.said


def test_the_expanded_view_is_asked_unless_it_asks_itself(rig):
    rig.manager._expanded_display_coordinator = _coordinator(rig.told)
    assert rig.change.request_mode("bubble") and rig.told == [("asked", "bubble")]
    rig.told.clear()
    assert rig.change.request_mode("bubble", through_takeover=False) and rig.told == []


def test_an_expanded_view_made_for_the_change_is_told_that_it_is_ready_first(rig, monkeypatch):
    monkeypatch.setattr(rig.manager.expanded_view, "is_capable", lambda _mode: True)
    monkeypatch.setattr(rig.manager.expanded_view, "make_coordinator", lambda: _coordinator(rig.told))
    assert rig.change.request_mode("bubble") and rig.told == ["ready", ("asked", "bubble")]


def test_a_completed_mode_is_stored_and_everything_that_shows_it_is_told(rig):
    rig.manager._expanded_display_coordinator = _coordinator(rig.told)
    rig.change.mode_completed("bubble")
    assert rig.settings.said == [("set", "widgets.spotify_visualizer.mode", "bubble"), ("save",)]
    assert rig.manager.look.widgets["spotify_visualizer"]["mode"] == "bubble"
    assert rig.told == ["menus", "admission", "frame", "next", "name", "expanded"]


# The preset --------------------------------------------------------------------------------------------------------------
def test_the_preset_that_is_chosen_already_is_not_chosen_again(rig, monkeypatch):
    import core.settings.visualizer_drawable as drawable
    import core.settings.visualizer_presets as presets
    from rendering.quick import context_menu

    monkeypatch.setattr(presets, "get_active_preset_index", lambda _settings, _mode: 2)
    monkeypatch.setattr(drawable, "preset_unmet_reason", lambda _mode, _index: "")
    monkeypatch.setattr(context_menu, "parse_preset_menu_payload", lambda payload: ("spectrum", int(payload)))
    asked = []
    monkeypatch.setattr(rig.change, "request_preset", lambda **kwargs: asked.append(kwargs) or True)
    assert rig.change.select_preset("2") is False and asked == []
    assert rig.change.select_preset("1") is True and asked == [{"index": 1}]


@pytest.mark.parametrize("fault", [TypeError, ValueError])
def test_a_preset_that_does_not_resolve_is_refused_and_does_not_raise(rig, monkeypatch, fault):
    def broken(*_args):
        raise fault("a damaged preset")

    monkeypatch.setattr(change_module, "_resolve_preset", broken)
    assert rig.change.request_preset() is False and rig.owner.asked == []


def _target(mode="spectrum"):
    return SimpleNamespace(mode=mode, visualizer_config={"mode": mode, "bars": [1, 2]}, custom_presets={"c": 1},
                           source_index=0, target_index=1, custom_presets_changed=False)


def test_a_completed_preset_is_stored_and_the_displays_go_by_it(rig):
    target = _target()
    rig.change.preset_completed("spectrum", expected_owner=rig.owner, target=target)
    assert rig.settings.said == [("preset", target.visualizer_config, target.custom_presets)]
    assert rig.manager.look.widgets["spotify_visualizer"] == target.visualizer_config
    assert rig.told == ["view", "menus", "frame", "next"]


@pytest.mark.parametrize("completed, running, wanted", [("bubble", "spectrum", "spectrum"), ("spectrum", "bubble", "spectrum"),
                                                        ("spectrum", "spectrum", "bubble")])
def test_a_preset_completed_for_another_mode_stores_nothing(rig, completed, running, wanted):
    rig.owner.controller.mode_id = running
    rig.change.preset_completed(completed, expected_owner=rig.owner, target=_target(wanted))
    assert rig.settings.said == [] and rig.told == []


def test_the_upscalers_are_prepared_with_each_activation(rig, monkeypatch):
    sections = []
    monkeypatch.setattr(change_module, "prepare_upscalers_for", sections.append)
    assert rig.change.request_mode("bubble") and len(sections) == 1


# A place from before each layout profile had its own ------------------------------------------------------------------------
@pytest.fixture
def older(rig, monkeypatch):
    import core.settings.visualizer_mode_registry as registry
    import rendering.custom_layout_commit as commit

    claimed = []

    def migrate(widgets, *, target_profile, source_variant):
        claimed.append((target_profile, source_variant))
        widgets["custom_layout"] = {"moved": source_variant}

    monkeypatch.setattr(commit, "migrate_visualizer_legacy_geometry", migrate)
    monkeypatch.setattr(registry, "get_visualizer_layout_profile", lambda mode: f"profile of {mode}")
    kinds = {"spectrum": "card", "bubble": "freeform_3d"}
    monkeypatch.setattr(registry, "get_visualizer_geometry_kind", kinds.__getitem__)

    def stored(*variants, mode="spectrum"):
        rig.settings.widgets["spotify_visualizer"]["mode"] = mode
        rig.settings.widgets["custom_layout"] = {
            "displays": {"one": {"spotify_visualizer": dict.fromkeys(variants, {})}}}
    return SimpleNamespace(claimed=claimed, stored=stored)


@pytest.mark.parametrize("mode, variants, source", [
    ("spectrum", ("default",), "default"), ("spectrum", ("default", "freeform_3d"), "default"),
    ("bubble", ("default", "freeform_3d"), "freeform_3d"), ("spectrum", ("freeform_3d",), None), ("spectrum", (), None)])
def test_an_older_place_goes_to_the_profile_that_used_it(rig, older, mode, variants, source):
    older.stored(*variants, mode=mode)
    rig.change.mode_completed("oscilloscope")
    assert older.claimed == ([(f"profile of {mode}", source)] if source else [])
    if source:
        assert rig.settings.said[0] == ("widgets", {"emit_change": False})      # nobody reloads for it
        assert rig.manager.look.widgets["custom_layout"] == {"moved": source}


def test_the_owners_own_marks_count_first_and_go_once_they_are_stored(rig, older, monkeypatch):
    older.stored("default")
    rig.owner.place.older_entry = ("its own", "freeform_3d")

    def full():
        raise OSError("disk full")

    monkeypatch.setattr(rig.settings, "save", full)
    with pytest.raises(OSError):
        rig.change.mode_completed("bubble")
    assert older.claimed == [("its own", "freeform_3d")]
    assert rig.owner.place.older_entry == ("its own", "freeform_3d")
    monkeypatch.undo()
    monkeypatch.setattr(change_module, "_claim_older_geometry", lambda *_args: None)
    rig.change.mode_completed("bubble")
    assert rig.owner.place.older_entry is None
