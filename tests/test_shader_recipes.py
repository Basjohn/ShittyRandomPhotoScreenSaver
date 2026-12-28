"""The tool that makes the app's own list of pipelines (``tools/shader_recipes.py``): what it plays, how a part's entries take
the old ones' place, when the list is stale; its session in the saver, and the proof's judgement. No graphics."""
from __future__ import annotations

import hashlib
from types import SimpleNamespace

import pytest

from core.shader_preparation import lists
from core.shader_preparation.lists import Entry
from core.shader_preparation.shader_index import PACK_FOLDERS, ShaderIndex, packs
from tools import shader_preparation_proof as proof
from tools import shader_recipes as recipes
from tools.shader_recipes_session import ShaderSession


def entry(name: str, *labels: str, ms: float = 500.0, shader: str = "held") -> Entry:
    recipe = name.encode()
    return Entry(hashlib.blake2b(recipe, digest_size=32).digest(), recipe, (shader,), tuple(sorted(labels)), ms)


def listed(*entries: Entry) -> dict[bytes, Entry]:
    return {each.key: each for each in entries}


# ------------------------------------------------------------------------------------------------------- what is played

def test_every_pack_of_ours_belongs_to_one_part():
    """A pack in none could change and leave the list standing. Those right in Qt Quick's folder draw the cards."""
    owned = [path for part in recipes.all_parts() for path in recipes.own_files(part)]
    assert len(owned) == len(set(owned))
    qt_quick = recipes.ROOT / PACK_FOLDERS[0]
    assert {path for path in packs() if path.parent != qt_quick} <= set(owned)
    assert not set(owned) & set(recipes.shared_files())


def test_a_mode_is_played_at_each_quality_only_if_its_code_reads_it():
    flat, solid = recipes.visualizer_cells("spectrum"), recipes.visualizer_cells("extruded_bubble")
    assert len({str(cell.settings) for cell in flat}) == 1
    per_label = {cell.label: 0 for cell in solid}
    for cell in solid:
        per_label[cell.label] += 1
    assert set(per_label.values()) == {8}                       # four qualities, with Variable Rate Shading and without


@pytest.mark.parametrize("mode", recipes.modes())
def test_two_in_a_row_are_never_one_preset(mode):
    """The app changes to a preset only from another one."""
    found = [cell.preset for cell in recipes.visualizer_cells(mode)]
    assert found and all(first != second for first, second in zip(found, found[1:]))


def test_a_transition_is_played_once_for_what_resolves_the_same():
    from rendering.transition_registry import iter_transition_descriptors

    count: dict[str, int] = {}
    for cell in recipes.transition_cells():
        count[cell.transition] = count.get(cell.transition, 0) + 1
    assert set(count) == {descriptor.setting_name for descriptor in iter_transition_descriptors()}
    assert count["Crossfade"] == 1 and count["Exploding Tiles"] > 1


# ---------------------------------------------------------------------------------------------- a part in the list's place

def test_a_part_that_was_played_again_replaces_all_it_had_asked_for():
    old = listed(entry("gone", "visualizer/spectrum/One"), entry("both", "visualizer/spectrum/One", "transition/wipe"),
                 entry("other", "visualizer/sphere/One"), entry("display"), entry("old display"))
    noted = listed(entry("new", "visualizer/spectrum/One"), entry("display"), entry("the photo's", "photo"),
                   entry("passing", "transition/ripple"), entry("other", "visualizer/spectrum/Two", ms=900.0))
    made = {each.recipe.decode(): each.labels for each in recipes.with_part(old, noted, "spectrum").values()}
    assert made == {"new": ("visualizer/spectrum/One",), "both": ("transition/wipe",), "display": (), "the photo's": ("photo",),
                    "other": ("visualizer/spectrum/Two", "visualizer/sphere/One")}


def test_a_late_frame_is_seen_in_its_own_time_only():
    from tools.shader_preparation_proof import frames

    swaps = [number * 11_000_000 for number in range(200)]
    swaps = [*swaps[:150], *(swap + 30_000_000 for swap in swaps[150:])]
    assert frames(swaps, 0, 1_000_000_000)["late"] == 0
    held = frames(swaps, 1_000_000_000, 3_000_000_000)
    assert held["late"] == 1 and held["longest_ms"][-1] == 41.0 and held["usual_ms"] == 11.0


def test_a_silence_that_only_the_compile_brings_is_told_and_no_other():
    """Each walk: a page that takes 60 ms to show by itself, and one that sticks for 50 ms in the last walk only."""
    from tools.shader_preparation_proof import in_settings

    ms, beats, parts = 1_000_000, [0], []
    for walk, sticks in (("without", 5), ("without", 5), ("while it compiles", 50)):
        for what, gap in (("slow: shown", 60), ("quick: shown", sticks)):
            began = beats[-1]
            beats += [began + gap * ms + n * 5 * ms for n in range(100)]
            parts.append((walk, what, began, beats[-1]))
    told = in_settings(beats, parts)
    assert told["only_with_it"] == {"quick: shown": [5.0, 50.0]}
    assert told["without"]["above"] == 2 and told["while it compiles"]["above"] == 2


def test_a_visualizer_that_comes_back_is_timed_from_the_close():
    from tools.shader_preparation_proof import coming_back

    swaps = [number * 11_000_000 for number in range(1000) if not 100 <= number < 150]
    back = coming_back(swaps, 101 * 11_000_000)
    assert back["after_ms"] == 539.0 and back["late"] == 0


def test_the_window_is_told_without_what_lies_off_the_display():
    from tools.shader_preparation_proof import window_in

    line = ("[QUICK_NATIVE_GEOMETRY] screen=0 generation=1 window_device=(0,-1,1920,1081) monitor_device=(0,0,1920,1080) "
            "overscan_device=(left=0,top=1,right=0,bottom=0) dpr=1.000")
    assert window_in(f"earlier\n{line}\nlater") == "1920x1080@100" and window_in("nothing of it") == ""


def test_a_built_module_beside_the_sources_is_none_of_them(tmp_path):
    """It is another file on every machine, and would make a good list stale."""
    folder = tmp_path / recipes.NATIVE
    folder.mkdir(parents=True)
    for name in ("route.py", "srpss_core.pyd", "srpss_core.abi3.so", "Qt6Core.dll", "srpss_core.pdb"):
        (folder / name).write_bytes(name.encode())
    assert recipes.shared_files(tmp_path) == [folder / "route.py"]


# --------------------------------------------------------------------------------------------------------------- is it stale

@pytest.fixture
def whole(tmp_path, monkeypatch):
    """A list of everything, made of what stands now, and a shared file to change."""
    shared = tmp_path / "shared.cpp"
    shared.write_bytes(b"one\ntwo\n")
    monkeypatch.setattr(recipes, "shared_files", lambda root=None: [shared])
    monkeypatch.setattr(recipes, "ROOT", recipes.ROOT)
    real = recipes.digest
    monkeypatch.setattr(recipes, "digest", lambda files, root=None, more="": real(
        files, tmp_path if list(files)[:1] == [shared] else recipes.ROOT, more))
    path = tmp_path / "list.json"
    labels = {cell.label for part in recipes.all_parts() for cell in recipes.cells(part)}
    recipes.write(path, listed(entry("all", *labels)), recipes.fingerprints())
    return SimpleNamespace(path=path, shared=shared, labels=labels)


HOLDS = ShaderIndex({"held": "a pack"})


def test_the_list_of_this_build_is_not_stale(whole):
    assert recipes.problems(whole.path, HOLDS) == []
    whole.shared.write_bytes(b"one\r\ntwo\r\n")                 # another checkout's line ends
    assert recipes.problems(whole.path, HOLDS) == []


def test_what_all_share_makes_every_part_stale(whole):
    whole.shared.write_bytes(b"one\nthree\n")
    assert recipes.stale_parts(whole.path) == recipes.all_parts()
    assert len(recipes.problems(whole.path, HOLDS)) == len(recipes.all_parts())


def test_a_parts_own_file_makes_only_that_one_stale(whole, monkeypatch):
    real = recipes.own_files
    monkeypatch.setattr(recipes, "own_files", lambda part, root=recipes.ROOT:
                        real(part)[:-1] if part == "sphere" else real(part))
    assert recipes.stale_parts(whole.path) == ["sphere"]


def test_what_is_shipped_and_has_no_entry_is_told_and_a_shader_that_is_gone(whole):
    missing = min(whole.labels)
    facts = lists.read_facts(whole.path)["parts"]
    recipes.write(whole.path, listed(entry("all", *(whole.labels - {missing})), entry("gone", shader="nowhere")), facts)
    assert recipes.problems(whole.path, HOLDS) == [f"{missing} has no entry",
                                                   "1 entries name a shader this build does not have"]
    assert len(recipes.problems(whole.path.with_name("none.json"), HOLDS)) == 1


def test_a_trial_never_takes_the_shipped_lists_place(capsys):
    with pytest.raises(SystemExit):
        recipes.main(["--only", "spectrum", "--cell", "High"])
    assert "--out" in capsys.readouterr().err


# ------------------------------------------------------------------------------------------------- the session in the saver

class Saver:
    """The parts of the engine the session drives; each cell compiles for ``compiles`` looks."""

    def __init__(self, compiles: int) -> None:
        self.compiles, self.left = compiles, 0
        self.chosen: list = []
        self.settings: dict = {"transitions": {"activation": {}, "durations": {}}}
        self.settings_manager = SimpleNamespace(set=self.settings.__setitem__, get=self.settings.__getitem__)
        self.display_manager = SimpleNamespace(
            visualizer_change=SimpleNamespace(request_preset=self._choose), has_running_transition=lambda: self.left > 0,
            visualizer_admission=SimpleNamespace(visualizer=SimpleNamespace(_mode_transition_phase="idle")))
        self.stopped = 0

    def _choose(self, *, index: int) -> bool:
        self.chosen.append((index, self.settings.get("scene3d.x")))
        self.left = self.compiles
        return index != 99

    def _show_next_image(self, *, origin: str) -> bool:
        self.chosen.append(self.settings["transitions"]["type"])
        self.left = self.compiles
        return True

    def in_flight(self) -> int:
        self.left -= self.left > 0
        return self.left

    def stop(self, *, reason: str) -> None:
        self.stopped += 1


def play(monkeypatch, tmp_path, cells, compiles=30, begin_until_s=1e6):
    from rendering.quick import bootstrap
    from tools import shader_recipes_session as module

    saver, clock, waiting = Saver(compiles), [0.0], []
    monkeypatch.setattr(bootstrap, "native_core", lambda: SimpleNamespace(pipelines=saver))
    monkeypatch.setattr(module, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    session = ShaderSession({"cells": cells, "play_s": 2.0, "begin_until_s": begin_until_s}, out=tmp_path, driver=None)
    session._after = lambda seconds, action: waiting.append((seconds, action))
    session._on_reveal(saver)
    while waiting:
        seconds, action = waiting.pop(0)
        clock[0] += seconds
        session._guarded(action)
    return session, saver


def test_each_preset_plays_on_after_its_last_compile(monkeypatch, tmp_path):
    cells = [{"label": "a", "preset": 0, "settings": {"scene3d.x": "High"}},
             {"label": "b", "preset": 4, "settings": {"scene3d.x": "Low"}}]
    session, saver = play(monkeypatch, tmp_path, cells)
    assert saver.chosen == [(4, "Low")]                         # the first is what the saver began with
    assert [done["label"] for done in session.done] == ["a", "b"] and saver.stopped == 1
    assert session.done[0]["seconds"] >= 2.0 and session.done[1]["seconds"] >= 2.0 + 28 * 0.1


def test_a_transition_is_the_next_image_and_waits_for_its_end(monkeypatch, tmp_path):
    session, saver = play(monkeypatch, tmp_path, [{"label": "a", "transition": "Wipe", "settings": {}}])
    stored = saver.settings["transitions"]
    assert saver.chosen == ["Wipe"] and stored["activation"]["Wipe"] and not stored["random_always"]
    assert len(session.done) == 1 and session.failure is None


def test_what_the_app_refuses_ends_the_run_and_is_told(monkeypatch, tmp_path):
    cells = [{"label": "a", "preset": 0, "settings": {}}, {"label": "b", "preset": 99, "settings": {}}]
    session, saver = play(monkeypatch, tmp_path, cells)
    assert len(session.done) == 1 and "refused preset 99" in session.failure and saver.stopped == 1


def test_no_cell_begins_that_the_run_has_no_time_for(monkeypatch, tmp_path):
    cells = [{"label": str(n), "preset": n % 2, "settings": {}} for n in range(9)]
    session, saver = play(monkeypatch, tmp_path, cells, begin_until_s=6.0)
    assert 0 < len(session.done) < 9 and session.failure is None and saver.stopped == 1


# ------------------------------------------------------------------------------------------------------------- the proof

def test_the_proof_tells_what_was_not_ready_from_what_nobody_listed():
    known = listed(entry("long", ms=900.0), entry("short", ms=40.0), entry("ready", ms=700.0))
    asked = listed(entry("long", ms=880.0), entry("short", ms=45.0), entry("ready", ms=20.0), entry("new", ms=300.0))
    assert [each.recipe for each in proof.in_full(asked, known)] == [b"long"]
    assert [each.recipe for each in proof.not_listed(asked, known)] == [b"new"]
    fewer, left_out = proof.without_the_longest(known, asked)
    assert left_out.recipe == b"long" and set(known) - set(fewer) == {left_out.key}
