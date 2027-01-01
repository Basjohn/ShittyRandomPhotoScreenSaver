"""Bounded immutable input sharing for repeated Studio family extractions, never their DSP results."""
import pytest


@pytest.fixture(scope="module")
def cached_clip_decode():
    from functools import lru_cache
    from widgets.spotify_visualizer.compact_clip import decode

    cached = lru_cache(maxsize=1)(decode)
    yield cached
    cached.cache_clear()


@pytest.fixture
def shared_clip_decode(monkeypatch, cached_clip_decode):
    """Only requesting tests share raw decoding; restore the original loader between cases."""
    monkeypatch.setattr("widgets.spotify_visualizer.compact_clip.decode", cached_clip_decode)
    return cached_clip_decode
