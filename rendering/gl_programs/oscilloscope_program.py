"""Oscilloscope: trace building, reaction rules and shaders (loaded only when the mode runs).

The mode draws the audio itself, as an analog scope's beam would. The capture keeps a contiguous
history of the newest samples while Oscilloscope is active (``BeatEngine.get_waveform_history``);
each logical frame turns it into one trace of ``TRACE_POINTS`` points in the content's unit square
(-1..1 both ways, y up):

- **Trace**: ``span`` of audio after a rising zero crossing of the smoothed signal (the trigger),
  chosen among the crossings of the last ``TRIGGER_SEARCH`` samples as the one whose shape best
  continues the previous trace, so a steady tone stands still and music scrolls only as much as it
  changes. The search reaches back over more than one capture block: a narrower one (it was about
  11 ms, against 10 ms blocks) never finds the previous trace again, and every frame then draws an
  unrelated slice of the music, which reads as static (operator, 30 Nov 2026). Longer spans than the trace
  has points are drawn as each bin's low and high (in the order they happened), the envelope a scope
  shows of dense audio, never an aliased subsample.
- **Ring**: the same trace wrapped clockwise around a circle from the top; its ends ease to the
  circle so the seam closes.
- **Phase**: the signal against itself ``delay`` later, turned 45 degrees: the swirling figures of
  an X/Y scope (a pure tone draws an ellipse, a chord a knot, noise a cloud).

Amplitude is the audio's own on a fixed scale: ``gain`` times the DC-free signal, softly limited by
tanh. Nothing is learned from the track (``Docs/Guides/Visualizer_Reactivity_Authoring.md`` 2A).

Reactions follow the shared musical rule in ``transient_bus``: the beam's **drive** (how brightly
it burns and glows) is the passage's share (``passage_ramp``) of how much the moment counts
(``musical_weight``), eased up quickly and down gently; each musical **onset** fires a flare
(``flare_strength``: its weight and emphasis on the fixed loudness scale times the passage's
share), which thickens and brightens the beam and decays over ``FLARE_DECAY`` seconds. The tone
(how bright the music sounds) is the centroid of the pre-AGC analysis spectrum, eased; the renderer
may tint the beam by it.

**Trace Calm** (``calm_trace``) carries the drawn shape over from frame to frame, a scope's
averaging: the new trace is blended in over up to ``CALM_MAX_S`` while the shape is rescaled to the
new trace's own loudness, so the size on the fixed scale stays the audio's own at once, and the blend
opens fully when the new trace is clearly louder (a hit's shape arrives at once). Phase carries its
figure the same way (``calm_phase``): the trigger finds the stretch of audio that continues the drawn
figure, both axes take one blend, and each axis keeps the size the newest window has, which is what Calm 0
draws. A clearly louder moment is drawn from the newest window itself.

**Afterglow** keeps earlier traces (one per ``GHOST_INTERVAL``, at most ``GHOST_CAPACITY``) that
fade on the logical clock, so the phosphor's persistence is authored state, never render history.

The renderer draws every trace in one instanced pass: each segment a quad around it whose fragment
measures the distance to the segment (an anti-aliased beam of the authored width), dimmer where the
beam moved faster when Analog Beam is up (a real CRT's writing speed), with a white-hot centre.
Overlapping segments and traces combine by their maximum, so joints never bead; the beam's light goes
to the emission attachment and the shared bloom spreads it into the glow.
"""

from __future__ import annotations

import math

import numpy as np

from widgets.spotify_visualizer.transient_bus import musical_emphasis, musical_weight, passage_ramp

SAMPLE_RATE = 48000              # capture's rate (audio_worker opens 48 kHz)
TRACE_POINTS = 384               # points per trace (low/high pairs of 192 bins for a long span)
GHOST_INTERVAL = 1.0 / 45.0      # seconds between kept afterglow traces
GHOST_CAPACITY = 15              # afterglow traces held (plus the live one)
MAX_TRACES = GHOST_CAPACITY + 1
TRIGGER_CANDIDATES = 64          # recent rising crossings the trigger compares
TRIGGER_SEARCH = 1600            # samples (about 33 ms at 48 kHz) the trigger may reach back
TRIGGER_NEWEST_BIAS = 0.05       # the trigger's slight preference for newer crossings
TEMPLATE_POINTS = 48             # samples of a trace the trigger compares with the previous one
SMOOTH_SAMPLES = 8               # the trigger's smoothing (samples): crossings of the low end
MAX_SMOOTHING = 32               # the drawn audio's widest moving average (samples at 48 kHz)
PHASE_MAX_STRETCH = 6.0          # how far the Phase figure's narrow axis may be widened
RING_RADIUS = 0.6                # the ring's rest radius (share of the half extent)
RING_SWING = 0.34                # how far the signal swings it in and out
RING_SEAM = 0.06                 # share of the ring over which each end eases to the circle
PHASE_SCALE = 0.82               # the phase figure's size at full signal
DRIVE_RISE = 0.08                # seconds: the drive's rise
DRIVE_FALL = 0.7                 # and its gentle fall
DRIVE_QUIET_SHARE = 0.3          # the drive's share in the track's quietest passage
FLARE_DECAY = 0.3                # seconds for a flare to fall to 1/e
FLARE_RISE = 0.03                # seconds: its rise toward a hit
FLARE_MAX_AGE = 0.5              # an onset taken later than this after it happened flares nothing
FLARE_QUIET_SHARE = 0.45
FLARE_MAX = 1.6
TONE_EASE = 0.35                 # seconds: the tone's easing
CALM_MAX_S = 0.08                # Trace Calm's blend time constant at 1
CALM_PHASE_MAX_S = 0.16          # and Phase's: a tangled figure shows every small move, so it holds longer
CALM_OPEN_RATIO = 1.3            # a new trace this much louder (RMS) than the drawn one opens the blend
CALM_MAX_RESCALE = 3.0           # the most the carried shape is scaled up to the new loudness
AFTERGLOW_MIN_S = 0.035          # the persistence time constant at Afterglow 0+ and its range
AFTERGLOW_RANGE_S = 0.3


def smoothing_samples(detail: float, rate: int = SAMPLE_RATE) -> int:
    """The drawn audio's moving-average width for Detail 0..1: about 1.5 kHz at 0 (flowing waves),
    every sample at 1 (the hiss of cymbals and breath)."""
    width = 1.0 + (1.0 - max(0.0, min(1.0, float(detail)))) ** 1.5 * (MAX_SMOOTHING - 1)
    return max(1, int(round(width * rate / SAMPLE_RATE)))


def condition(samples, gain: float, smoothing: int = 1) -> np.ndarray:
    """DC-free samples, averaged over ``smoothing`` samples (``smoothing_samples``), at ``gain``,
    softly limited to -1..1 (a fixed scale)."""
    signal = np.asarray(samples, dtype=np.float32)
    if signal.size == 0:
        return signal
    signal = signal - np.float32(signal.mean())
    if smoothing > 1 and signal.size > smoothing:
        signal = np.convolve(signal, np.full(smoothing, 1.0 / smoothing, dtype=np.float32), mode="same")
    return np.tanh(signal * np.float32(gain))


def _smoothed(signal: np.ndarray) -> np.ndarray:
    kernel = np.full(SMOOTH_SAMPLES, 1.0 / SMOOTH_SAMPLES, dtype=np.float32)
    return np.convolve(signal, kernel, mode="same")


def _template_positions(window: int) -> np.ndarray:
    return (np.arange(TEMPLATE_POINTS) * (window / TEMPLATE_POINTS)).astype(np.int64)


def trace_template(signal: np.ndarray, start: int, window: int) -> np.ndarray:
    """The trace's coarse shape the next frame's trigger matches."""
    return signal[start + _template_positions(window)]


def trigger_start(signal: np.ndarray, window: int, previous: np.ndarray | None) -> int:
    """Where a ``window``-sample trace starts: a recent rising zero crossing of the smoothed
    signal with ``window`` samples after it, the one that best continues ``previous`` (a
    ``trace_template``), slightly favouring the newest; the newest window when none crosses."""
    count = signal.size
    newest = max(0, count - window)
    if count <= window + 2:
        return newest
    search = min(newest - 1, max(window // 2, TRIGGER_SEARCH))
    low = newest - search
    smooth = _smoothed(signal[low - 1:newest + 1])
    rising = np.nonzero((smooth[:-1] < 0.0) & (smooth[1:] >= 0.0))[0] + low
    rising = rising[rising <= newest]
    if rising.size == 0:
        return newest
    candidates = rising[-TRIGGER_CANDIDATES:]
    if previous is None or previous.size != TEMPLATE_POINTS:
        return int(candidates[-1])
    shapes = signal[candidates[:, None] + _template_positions(window)[None, :]]
    error = np.abs(shapes - previous[None, :]).mean(axis=1)
    error += TRIGGER_NEWEST_BIAS * (candidates[-1] - candidates) / max(1, window)
    return int(candidates[int(np.argmin(error))])


def _envelope(segment: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(x 0..1, y) of ``TRACE_POINTS`` points along ``segment``."""
    count = segment.size
    if count <= TRACE_POINTS:
        x = np.linspace(0.0, 1.0, TRACE_POINTS, dtype=np.float32)
        y = np.interp(x * (count - 1), np.arange(count, dtype=np.float32), segment).astype(np.float32)
        return x, y
    bins = TRACE_POINTS // 2
    edges = np.linspace(0, count, bins + 1).astype(np.int64)
    lows = np.minimum.reduceat(segment, edges[:-1])
    highs = np.maximum.reduceat(segment, edges[:-1])
    rising = segment[edges[1:] - 1] >= segment[edges[:-1]]
    y = np.empty(TRACE_POINTS, dtype=np.float32)
    y[0::2] = np.where(rising, lows, highs)
    y[1::2] = np.where(rising, highs, lows)
    width = (edges[1:] - edges[:-1]).astype(np.float32)
    x = np.empty(TRACE_POINTS, dtype=np.float32)
    x[0::2] = (edges[:-1] + 0.25 * width) / count
    x[1::2] = (edges[:-1] + 0.75 * width) / count
    return x, y


def _bin_means(segment: np.ndarray) -> np.ndarray:
    count = segment.size
    if count <= TRACE_POINTS:
        x = np.linspace(0.0, count - 1, TRACE_POINTS, dtype=np.float32)
        return np.interp(x, np.arange(count, dtype=np.float32), segment).astype(np.float32)
    edges = np.linspace(0, count, TRACE_POINTS + 1).astype(np.int64)
    sums = np.add.reduceat(segment, edges[:-1])
    return (sums / (edges[1:] - edges[:-1])).astype(np.float32)


def trace_shape(signal: np.ndarray, start: int, window: int) -> tuple[np.ndarray, np.ndarray]:
    """(x 0..1, y) of the Trace or Ring display for ``window`` samples of ``signal`` from ``start``;
    x depends only on ``window``."""
    return _envelope(signal[start:start + window])


def calm_trace(shown: np.ndarray | None, y: np.ndarray, dt: float, calm: float) -> np.ndarray:
    """Trace Calm: the y to draw, carrying ``shown`` (last frame's drawn y, None to start afresh)
    toward the new trace ``y`` over ``dt`` seconds at Calm 0..1. Calm 0 draws ``y`` itself."""
    calm = max(0.0, min(1.0, float(calm)))
    if calm <= 0.0 or shown is None or shown.shape != y.shape or dt <= 0.0:
        return y
    blend = 1.0 - math.exp(-dt / (calm * CALM_MAX_S))
    loud = float(np.sqrt(np.mean(y * y)))
    drawn = float(np.sqrt(np.mean(shown * shown)))
    if drawn <= 1e-6:
        return y
    if loud > CALM_OPEN_RATIO * drawn:
        blend = min(1.0, blend + loud / drawn - CALM_OPEN_RATIO)
    mixed = shown + (y - shown) * np.float32(blend)
    level = float(np.sqrt(np.mean(mixed * mixed)))
    if level > 1e-6:
        mixed = mixed * np.float32(min(CALM_MAX_RESCALE, loud / level))
    return np.clip(mixed, -1.0, 1.0).astype(np.float32)


def shape_points(display: str, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """The Trace or Ring display's points (``TRACE_POINTS`` x 2, float32) for a ``trace_shape``."""
    if display == "Ring":
        t = np.minimum(x, 1.0 - x) / RING_SEAM
        ease = np.where(t < 1.0, t * t * (3.0 - 2.0 * t), 1.0).astype(np.float32)
        radius = RING_RADIUS + RING_SWING * y * ease
        angle = 0.5 * math.pi - x * (2.0 * math.pi)
        return np.stack((radius * np.cos(angle), radius * np.sin(angle)), axis=1).astype(np.float32)
    return np.stack((x * 2.0 - 1.0, y), axis=1).astype(np.float32)


def trace_points(display: str, signal: np.ndarray, start: int, window: int) -> np.ndarray:
    """The Trace or Ring display's points (``TRACE_POINTS`` x 2, float32) for ``window`` samples
    of ``signal`` from ``start``."""
    x, y = trace_shape(signal, start, window)
    return shape_points(display, x, y)


def _phase_spans(count: int, window: int, delay: int) -> tuple[int, int]:
    """(window, delay) in samples as ``count`` samples allow."""
    delay = max(1, min(int(delay), max(1, count // 4)))
    return max(2, min(int(window), count - delay)), delay


def phase_points(signal: np.ndarray, window: int, delay: int, start: int | None = None) -> np.ndarray:
    """The Phase display's points: ``window`` samples from ``start`` (the newest ones when None)
    against themselves ``delay`` later, averaged into ``TRACE_POINTS`` bins and turned 45 degrees."""
    window, delay = _phase_spans(signal.size, window, delay)
    start = signal.size - window - delay if start is None else start
    a = _bin_means(signal[start:start + window])
    b = _bin_means(signal[start + delay:start + delay + window])
    scale = PHASE_SCALE / math.sqrt(2.0)
    difference, total = (a - b) * scale, (a + b) * scale
    # A delay short against the music's low notes leaves the two moments nearly equal, so the
    # difference axis is thin: widen it toward the other's spread (its shape only; the size stays
    # the audio's own on the fixed scale).
    spread = float(np.sqrt(np.mean(total * total)))
    narrow = float(np.sqrt(np.mean(difference * difference)))
    if narrow > 1e-6 and spread > narrow:
        difference *= min(PHASE_MAX_STRETCH, spread / narrow)
    return np.stack((difference, total), axis=1).astype(np.float32)


def calm_phase(shown: np.ndarray | None, template: np.ndarray | None, signal: np.ndarray, window: int,
               delay: int, dt: float, calm: float) -> tuple[np.ndarray, np.ndarray | None]:
    """Trace Calm for the Phase figure: (the points to draw, the ``template`` the next frame matches).

    ``shown`` is the figure drawn last (None to start afresh). The new figure starts where the trigger finds
    ``template`` again, so point for point it is the same part of the sound; both axes then take one blend, and
    each is brought to the size it has in the newest window. Calm 0 draws the newest window itself."""
    newest = phase_points(signal, window, delay)
    calm = max(0.0, min(1.0, float(calm)))
    if calm <= 0.0:
        return newest, None
    window, delay = _phase_spans(signal.size, window, delay)
    latest = signal.size - window - delay
    drawn = 0.0 if shown is None or dt <= 0.0 else float(np.sqrt(np.mean(shown * shown)))
    ratio = float(np.sqrt(np.mean(newest * newest))) / drawn if drawn > 1e-6 else math.inf
    if ratio == math.inf or ratio > CALM_OPEN_RATIO:
        start, figure = latest, newest
    else:
        start = trigger_start(signal[:signal.size - delay], window, template)
        figure = phase_points(signal, window, delay, start)
    match = trace_template(signal, start, window)
    if ratio == math.inf:
        return figure, match
    blend = 1.0 - math.exp(-dt / (calm * CALM_PHASE_MAX_S)) + max(0.0, ratio - CALM_OPEN_RATIO)
    if blend >= 1.0:
        return figure, match
    mixed = shown + (figure - shown) * np.float32(blend)
    size, level = (np.sqrt(np.mean(points * points, axis=0)) for points in (newest, mixed))
    mixed = mixed * np.minimum(CALM_MAX_RESCALE, size / np.maximum(level, 1e-6))
    return mixed.astype(np.float32), match


def flat_points(display: str) -> np.ndarray:
    """A resting trace: a flat line, the ring's circle, or the phase figure's dot."""
    zeros = np.zeros(TRACE_POINTS, dtype=np.float32)
    if display == "Phase":
        return np.stack((zeros, zeros), axis=1)
    x = np.linspace(0.0, 1.0, TRACE_POINTS, dtype=np.float32)
    if display == "Ring":
        angle = 0.5 * math.pi - x * (2.0 * math.pi)
        return np.stack((RING_RADIUS * np.cos(angle), RING_RADIUS * np.sin(angle)), axis=1).astype(np.float32)
    return np.stack((x * 2.0 - 1.0, zeros), axis=1)


def beam_drive_target(loudness: float, presence: float, intensity: float) -> float:
    """0..1: how brightly the beam burns now (the passage's share of how much the moment counts)."""
    return musical_weight(loudness, presence) * passage_ramp(intensity, DRIVE_QUIET_SHARE)


def flare_strength(magnitude: float, loudness: float, presence: float, intensity: float) -> float:
    """A flare's strength (0 .. ``FLARE_MAX``) for an onset (``MusicalOnset``) at passage ``intensity``."""
    hit = 0.4 + 0.6 * max(0.0, min(1.0, float(magnitude) / 3.0))
    strength = (musical_weight(loudness, presence) * musical_emphasis(loudness) * hit
                * passage_ramp(intensity, FLARE_QUIET_SHARE))
    return max(0.0, min(FLARE_MAX, strength))


def spectral_tone(spectrum) -> float | None:
    """0..1: how bright the music sounds (the analysis spectrum's centroid), None in silence."""
    values = np.asarray(spectrum, dtype=np.float32)
    if values.size < 2:
        return None
    total = float(values.sum())
    if not math.isfinite(total) or total <= 1e-6:
        return None
    centroid = float((values * np.arange(values.size, dtype=np.float32)).sum()) / total / (values.size - 1)
    return max(0.0, min(1.0, (centroid - 0.12) / 0.45))


def ghost_alpha(age: float, afterglow: float) -> float:
    """An afterglow trace's brightness after ``age`` seconds (0 when Afterglow is 0)."""
    if afterglow <= 0.0:
        return 0.0
    tau = AFTERGLOW_MIN_S + AFTERGLOW_RANGE_S * float(afterglow)
    return 0.6 * math.exp(-max(0.0, float(age)) / tau)


def ghost_lifetime(afterglow: float) -> float:
    return 3.0 * (AFTERGLOW_MIN_S + AFTERGLOW_RANGE_S * float(afterglow))


# ---- Shaders --------------------------------------------------------------------------------------

#: The traces' points' storage binding. The beam and graticule shaders are files beside the 2D modes' fragments
#: (``widgets/spotify_visualizer/shaders/oscilloscope_*``): the Python renderer composes them and the native core
#: draws their packs (one source, N5.1).
POINT_BINDING = 3
