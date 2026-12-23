"""What more than one mode hears in the music, on fixed scales: how strong a hit is, and how loud the voice sings.

Pure numbers with no mode's own state, so a mode takes them without loading another mode's frame runtime
(``tests/test_visualizer_mode_dormancy.py``): Neon Lake's drive and Water Swell, Concrete Rain's street. Nothing here is
learned from a track or compared with what it did before (``Docs/Guides/Visualizer_Reactivity_Authoring.md`` 2B).
"""
from __future__ import annotations

import math
from functools import lru_cache

from widgets.spotify_visualizer.transient_bus import audible

#: A hit is as strong as its own part of the music jumps in it: how far the bass (kick), or the middle or the top (snare),
#: stands above the lowest it was within ``HIT_SPAN`` seconds, on the fixed scale. ``1 - exp(-(jump / whole) ** steep)``;
#: weaker ones than ``HIT_LEAST`` are not shown. Never the onset's own ``magnitude``, ``strength`` or ``presence``: those
#: weigh it against what was heard before (``Docs/Guides/Visualizer_Reactivity_Authoring.md`` 2B), so one kick would
#: differ from the next. The bus only says that something was struck.
#: In a passage no louder than the first of ``HIT_PASSAGE`` a hit counts for ``HIT_SOFTEST`` of itself, from the second on for
#: all of it (``transient_bus.PassageIntensity``: a fixed scale too, up within .4 s), so a soft intro stays soft and the
#: beat's coming is seen. A single soft note is as loud as a drum for a moment, so its own loudness tells nothing.
HIT_SPAN, HIT_LEAST = 0.05, 0.12
HIT_SCALE = {"kick": (0.27, 2.9), "snare": (0.31, 2.5)}
HIT_PASSAGE = (0.36, 0.46)
HIT_SOFTEST = 0.2

# The music drive (Vertex Trace's pace, the clouds' and the nebula's drift): the analysis spectrum's bands in the voice's
# range, by frequency (a lane by index moves with the block: at 512 samples the Low-Mid lane sat at 280-860 Hz and lost
# a vocal song), read on a fixed scale, never a level learned from the track. Measured with
# ``tools/visualizer_replay/vocal_tracking.py`` on nine recordings (18 Dec): it follows the recordings' own vocal band
# (median r +0.93 at a 256-sample block, +0.97 at 512; the least +0.82, +0.68) and spreads the same at both.
VOICE_BAND = (300.0, 3400.0)       # Hz: the bands whose centres lie here make the voice
MUSIC_DRIVE_SCALE = (1.1, 2.9)     # the voice at the reference block where the drive is 0 and where it would reach 1
MUSIC_DRIVE_BLOCK_EXPONENT = 0.15  # a 512-sample block reads the voice 7 % higher; this brings it to the reference


def follow(value: float, target: float, seconds: tuple[float, float], dt: float) -> float:
    """``value`` after ``dt`` on its way to ``target``: the same however the time is cut into frames."""
    return target + (value - target) * math.exp(-dt / (seconds[0] if target > value else seconds[1]))


def unit(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def hit_strength(kind: str, jump: float, intensity: float) -> float:
    """How strong a hit of ``kind`` is whose part of the music jumps by ``jump`` in a passage of ``intensity``, 0 for one too
    weak to show."""
    (whole, steep), (soft, loud) = HIT_SCALE[kind], HIT_PASSAGE
    strength = 1.0 - math.exp(-((max(0.0, jump) / whole) ** steep))
    strength *= HIT_SOFTEST + (1.0 - HIT_SOFTEST) * unit((intensity - soft) / (loud - soft))
    return strength if strength >= HIT_LEAST else 0.0


@lru_cache(maxsize=16)
def voice_bands(count: int, fft_bins: int) -> tuple[int, ...]:
    from widgets.spotify_visualizer.raw_audio_scale import analysis_band_centres

    low, high = VOICE_BAND
    return tuple(band for band, centre in enumerate(analysis_band_centres(count, fft_bins)) if low <= centre <= high)


def music_drive_target(spectrum, fft_bins: int, loudness: float) -> float:
    """The music drive's target, 0..1, from the analysis spectrum (``get_pre_agc_analysis_spectrum``) analysed over
    ``fft_bins`` (``get_analysis_fft_bins``; 0: unknown, read as the reference block: only a replay of recorded lanes
    without their PCM, which judges nothing by this drive) at ``loudness`` (the bus's
    absolute level): the mean of its ``VOICE_BAND`` bands, linear on ``MUSIC_DRIVE_SCALE`` up to 0.8, then easing
    toward 1 without reaching it, so a loud voice never pins; near-silence (``audible``) drives nothing."""
    from widgets.spotify_visualizer.raw_audio_scale import WAVEFORM_REFERENCE_FFT, raw_at_reference_fft

    reference = WAVEFORM_REFERENCE_FFT // 2
    bins = int(fft_bins) if fft_bins > 0 else reference
    bands = voice_bands(len(spectrum), bins) if spectrum else ()
    if not bands:
        return 0.0
    voice = sum(float(spectrum[band]) for band in bands) / len(bands)
    voice = raw_at_reference_fft(max(0.0, voice), reference / bins, MUSIC_DRIVE_BLOCK_EXPONENT)
    low, high = MUSIC_DRIVE_SCALE
    level = max(0.0, (voice - low) / (high - low))
    if level > 0.8:
        level = 0.8 + 0.2 * (1.0 - math.exp(-(level - 0.8) / 0.2))
    return min(1.0, level) * audible(float(loudness))


__all__ = ["HIT_SCALE", "HIT_SPAN", "VOICE_BAND", "follow", "hit_strength", "music_drive_target", "unit", "voice_bands"]
