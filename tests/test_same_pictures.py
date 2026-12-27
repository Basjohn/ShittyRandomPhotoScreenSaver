"""The comparison of two trees' pictures (``tools/visualizer_replay/same_pictures.py``) misses no pixel, says where it is, and
refuses to compare what was not drawn alike."""
from __future__ import annotations

import json
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from tools.visualizer_replay import same_pictures as sp


def _drawn(folder, pictures):
    folder.mkdir()
    for index, rows in pictures.items():
        Image.fromarray(rows).save(folder / f"{index:06d}.png")
    (folder / "sums.json").write_text(json.dumps({str(i): ["1.000", sp.piece_sums(r)] for i, r in pictures.items()}))
    return str(folder)


def _picture(seed=0):
    return np.random.default_rng(seed).integers(0, 255, (70, 100, 3), np.uint8)       # neither side a whole number of pieces


def test_one_level_in_one_pixel_is_found_and_placed(tmp_path, capsys):
    rows = _picture()
    before = _drawn(tmp_path / "before", {3: rows, 9: rows})
    assert sp.compare(SimpleNamespace(before=before, after=_drawn(tmp_path / "same", {3: rows, 9: rows}))) == 0
    assert "SAME 2 of 2" in capsys.readouterr().out
    other = rows.copy()
    other[69, 99, 2] ^= 1                                                              # the last pixel, in the smallest piece
    assert sp.compare(SimpleNamespace(before=before, after=_drawn(tmp_path / "other", {3: rows, 9: other}))) == 1
    said = capsys.readouterr().out
    assert "picture 9" in said and "1 pixels, at most 1 of 255" in said and "(96, 64)" in said and "NOT THE SAME 1 of 2" in said


def test_other_passages_are_no_comparison(tmp_path):
    with pytest.raises(SystemExit):
        sp.compare(SimpleNamespace(before=_drawn(tmp_path / "a", {1: _picture()}), after=_drawn(tmp_path / "b", {2: _picture()})))


def test_the_pictures_are_spread_over_each_passage():
    wanted, low, high = sp.spread([i / 10 for i in range(100)], ["1:2:3", "6:7:2"])
    assert (sorted(wanted), low, high) == ([10, 14, 19, 60, 69], 1.0, 7.0)
    with pytest.raises(SystemExit):
        sp.spread([0.0, 1.0], ["5:6:2"])
