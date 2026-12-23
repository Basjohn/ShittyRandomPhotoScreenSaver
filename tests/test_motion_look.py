"""``tools/motion_look.py``: a film becomes one page that shows where it jumps. Made-up films, no window, no GPU."""
from __future__ import annotations

import numpy as np
import pytest

from tools import artifact_paths, evidence_media, motion_look


def _film(count: int = 40, pop_at: int | None = None) -> np.ndarray:
    """A bar that glides to the right; from ``pop_at`` on a square stands in the lower right corner at once."""
    film = np.zeros((count, 90, 160, 3), np.uint8)
    for n in range(count):
        film[n, 20:40, n:n + 20] = 200
        if pop_at is not None and n >= pop_at:
            film[n, 60:85, 120:150] = 255
    return film


def test_the_largest_jump_is_the_pop_and_the_cut_holds_its_place():
    film = _film(pop_at=17)
    grey = motion_look.small(film)
    differences = np.abs(np.diff(grey, axis=0))
    assert motion_look.largest_jumps(differences.mean(axis=(1, 2)), 1) == [16]
    x, y, w, h = motion_look.place_of(differences[16], 90 // grey.shape[1], film)
    assert x <= 120 and y <= 60 and x + w >= 150 and y + h >= 85


def test_jumps_stand_apart_and_a_still_film_has_none():
    assert motion_look.largest_jumps(np.array([0, 5, 4, 0, 0, 0, 0, 3.0]), 3) == [1, 7]
    assert motion_look.largest_jumps(np.zeros(20), 3) == []


@pytest.mark.parametrize("kind", ("webp", "folder", "npy"))
def test_every_kind_of_film_gives_a_page(tmp_path, kind):
    from PIL import Image

    film = _film(12, pop_at=6)
    pictures = [Image.fromarray(one) for one in film]
    if kind == "webp":
        source = tmp_path / "film.webp"
        pictures[0].save(source, save_all=True, append_images=pictures[1:], duration=50, lossless=True)
    else:
        source = tmp_path / "film"
        source.mkdir()
        if kind == "npy":
            np.save(source / "frames.npy", film)
        else:
            for n, one in enumerate(pictures):
                one.save(source / f"{n:03}.png")
    assert motion_look.frames_of(source).shape == film.shape
    with artifact_paths.use_root(tmp_path / ".artifacts"):
        out = artifact_paths.evidence_dir("visualizers/sphere", "motion", "made_up") / "page.png"
        assert evidence_media.finish(motion_look.main([str(source), "--out", str(out), "--crop", "0,10,160,80"])) == 0
        with Image.open(out) as page:
            assert page.width == motion_look.WIDTH


def test_one_frame_is_no_film():
    with pytest.raises(ValueError):
        motion_look.page(_film(1), fps=60)
