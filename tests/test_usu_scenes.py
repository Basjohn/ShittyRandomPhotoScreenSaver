"""Transition media draws a dark and a bright Usu scene and cycles through the scenes (operator, 20 Dec 2026)."""
from __future__ import annotations

import pytest


def _scenes(tmp_path, greys):
    from PIL import Image

    paths = []
    for index, grey in enumerate(greys, start=1):
        path = tmp_path / f"UsuScene{index}.png"
        Image.new("RGB", (32, 18), (grey,) * 3).save(path)
        paths.append(path)
    return paths


def test_scenes_are_every_numbered_file_in_number_order(tmp_path) -> None:
    from tools.usu_scenes import scene_paths

    _scenes(tmp_path, [10] * 11)
    (tmp_path / "notes.png").write_bytes(b"")
    assert [path.name for path in scene_paths(tmp_path)] == [f"UsuScene{index}.png" for index in range(1, 12)]


def test_pairs_are_one_dark_and_one_bright_scene_and_fall_back_to_the_extremes() -> None:
    from tools.usu_scenes import CONTRAST, contrasting_pairs

    lumas = [90.0, 85.0, 20.0, 95.0]
    pairs = contrasting_pairs(lumas)
    assert all(lumas[a] - lumas[b] >= CONTRAST for a, b in pairs)            # bright first, then dark
    assert {frozenset(pair) for pair in pairs} == {frozenset((0, 2)), frozenset((1, 2)), frozenset((3, 2))}
    assert pairs[0] == (3, 2)                                                 # the most contrasting first
    assert contrasting_pairs([50.0, 52.0, 60.0]) == ((2, 0),)                 # none contrasts: the extremes
    with pytest.raises(ValueError):
        contrasting_pairs([50.0])


def test_each_regeneration_takes_the_next_pair_and_wraps(tmp_path) -> None:
    from tools.usu_scenes import contrasting_pairs, next_pair

    names = ["a.png", "b.png", "c.png", "d.png"]
    lumas = [90.0, 85.0, 20.0, 95.0]
    pairs = contrasting_pairs(lumas)
    seen, previous = [], None
    for _ in range(len(pairs) + 1):
        pair = next_pair(names, lumas, previous)
        seen.append(pair)
        previous = [names[pair[1]], names[pair[0]]]                           # recorded in either order
    assert seen[:len(pairs)] == list(pairs) and seen[-1] == pairs[0]
    assert next_pair(names, lumas, ["gone.png", "a.png"]) == pairs[0]          # a stale record starts over


def test_the_onboarding_strips_record_their_pair_and_the_next_build_moves_on(tmp_path, monkeypatch) -> None:
    import json
    from tools import onboarding_preview_foundry as foundry, usu_scenes

    scenes_dir = tmp_path / "scenes"
    scenes_dir.mkdir()
    paths = _scenes(scenes_dir, [200, 30, 120])
    monkeypatch.setattr(usu_scenes, "SCENES_DIR", scenes_dir)
    monkeypatch.setattr(usu_scenes, "scene_paths", lambda directory=scenes_dir: tuple(paths))
    source = tmp_path / "source"
    source.mkdir()
    (source / foundry.PREVIEW_RUNS_FILE).write_text(json.dumps({"visualizer_previews": []}), encoding="utf-8")

    first = foundry.next_transition_scenes(source)
    assert [path.name for path in first] == ["UsuScene1.png", "UsuScene2.png"]   # the brightest, then the darkest
    foundry.record_transition_scenes(first, source)
    runs = json.loads((source / foundry.PREVIEW_RUNS_FILE).read_text(encoding="utf-8"))
    assert runs["visualizer_previews"] == [] and runs["transition_scenes"] == ["UsuScene1.png", "UsuScene2.png"]
    second = foundry.next_transition_scenes(source)
    assert set(second) != set(first) and paths[1] in second                     # another pair, still with the dark one
