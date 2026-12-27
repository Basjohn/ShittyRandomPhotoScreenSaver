"""Light flicker: how often a Visualizer's light swings between bright and dark, on recorded music, in drawn pixels.

A person with photosensitive epilepsy watches this screensaver, so a mode's light has a hard ceiling and an aim far
below it (operator, 22 Dec: "Light activity is good but flickering will kill me"). A recording is replayed through the
production DSP and the mode's own runtime, every logical frame is drawn by the screensaver's native route in the hidden
host (no shown window) with the card filling the picture on black, and the picture is read as relative luminance.

**The ceiling** (a verdict of FAIL):

* WCAG 2.2, success criterion 2.3.1. A *general flash* is a pair of opposing changes of relative luminance of 10 % or
  more of its maximum where the darker image is below 0.80. A *red flash* is a pair of opposing changes to or from a
  saturated red: R/(R+G+B) >= 0.8 in one of the two states, which lie more than 0.2 apart in the CIE 1976 UCS diagram.
  No more than three of either within any one second, unless the flashing area at one time stays under a quarter of
  every 10 degree field (estimated as a third of the picture's width by a third of its height).
  https://www.w3.org/WAI/WCAG22/Understanding/three-flashes-or-below-threshold.html
* ITU-R BT.1702-3 (11/2023), Annex 1, guideline 1 (the broadcast rule Harding's test applies): a pair of opposing
  changes of 20 cd/m2 or more, the darker image below 160 cd/m2 (10 % and 80 % of the 200 cd/m2 SDR white), over more
  than a quarter of the screen, more than three times in any one second.

A cell of the picture flashes when it swings together with the light around it (a window of ``LIGHT``): where a bright
patch slides over a dark one some cells rise as others fall, and nothing flashes. The strict reading, every cell for
itself, stands beside it as ``cells``.

**The aim.** The ceiling is about seizures at a tenth of full white; a lamp can flicker unpleasantly far below it. So
each *light* (a window a ninth of the picture's width and a sixth of its height, slid over the picture) is also read in
CIE lightness L*, as the eye takes it: how many pairs of opposing swings of ``VISIBLE_SWING`` L* or more it makes in a
second (``flickers a second``: its usual second, its busy one and its worst), and how much lighter one frame and a tenth
of a second make it. A light that follows the music rises and falls some; one that strobes shows here at once.

**Movement is no flicker** and never a fault (operator, the same day: "rain is not a general trigger"): rain, particles,
sparkle, blocks that rise and fall. Fine detail averages out of a light's window; what is left of each small cell beside
its own window is reported apart as ``detail``. A large shape that moves does not average out: its lit side comes and
goes in every window it crosses. Where a mode's lights can be put out without moving anything (``UNLIT``) every frame is
drawn twice, with them and without, and the figures named ``own`` are those of the light alone: how many times brighter it
makes what is there, on a shape as bright as is usual at that place and never moves (``still``). There the verdict is
the light's; for any other mode it is the whole picture's, movement and all.

    python -m tools.visualizer_replay.light_flicker --mode sphere --preset 1 --out <evidence dir>
        [--clips anything_mixed2,1985_loud1] [--start 0] [--seconds 60] [--size 480x270] [--set key=json ...]
        [--sheet 12.5,31.0] [--sheet-size 960x540]

``--sheet``: at each of these seconds eight pictures in a row, 33 ms apart, as one still sheet.
"""
from __future__ import annotations

import argparse
import json
import sys
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

#: The picture's cells: every frame is kept as the mean linear colour of each.
GRID = (32, 18)
#: A 10 degree field (a third of the picture each way) and one light, in cells.
FIELD = (11, 6)
LIGHT = (4, 3)
#: WCAG / BT.1702: the share of a field (or of the screen) that has to flash at one time, the swing and the dark side.
AREA = 0.25
FLASH = 0.10
DARK_SIDE = 0.80
#: Cells that swing the same way within this many seconds flash together (generous: it can only find more).
TOGETHER_S = 0.1
CEILING = 3.0
RED_SHARE = 0.8
RED_DISTANCE = 0.2
#: An opposing swing of a light's lightness the eye takes for a flicker of that light (CIE L*, of 100).
VISIBLE_SWING = 6.0
#: Half of the luminance under which a place is bare.
BARE = 0.01
SHEET_FRAMES = 8
SHEET_STEP_S = 0.033


# ---------------------------------------------------------------------------------------- the same moment, lights out

def _sphere_unlit(state):
    from widgets.spotify_visualizer.render_state import freeze_render_fields

    dark = {"sphere_inner_glow": 0.0, "sphere_edge_glints": 0.0, "sphere_body_light": 0.0}
    return replace(state, zone_lights=(0.0,) * len(state.zone_lights), tracer_drive=0.0,
                   parameters=freeze_render_fields({**dict(state.parameters), **dark}))


#: By mode: its state of a moment with every light the music plays put out and every shape where it is.
UNLIT = {"sphere": _sphere_unlit}


# ------------------------------------------------------------------------------------------------ the drawn pictures

def cell_means(rows: np.ndarray, grid=GRID) -> np.ndarray:
    """``rows`` (8-bit sRGB, top down) as mean linear RGB per cell: (rows of cells, columns of cells, 3)."""
    value = _LINEAR[rows[..., :3]]
    height, width = value.shape[:2]
    ys = np.linspace(0, height, grid[1] + 1).round().astype(int)
    xs = np.linspace(0, width, grid[0] + 1).round().astype(int)
    summed = np.add.reduceat(np.add.reduceat(value, ys[:-1], axis=0), xs[:-1], axis=1)
    return (summed / (np.diff(ys)[:, None, None] * np.diff(xs)[None, :, None])).astype(np.float32)


def _linear_table() -> np.ndarray:
    value = np.arange(256) / 255.0
    return np.where(value <= 0.04045, value / 12.92, ((value + 0.055) / 1.055) ** 2.4).astype(np.float32)


_LINEAR = _linear_table()


def draw_clip(clip, mode: str, settings: dict, *, start: float, seconds: float, size: tuple[int, int], on_frame,
              wanted=None, unlit: bool = False, quality=None, background=(0, 0, 0),
              shadow_color=(0, 0, 0, 0)) -> int:
    """``clip`` replayed from its beginning through ``mode`` with ``settings``; every logical frame from ``start`` on
    (or the frame indices ``wanted``) is drawn at ``size`` with the card filling the picture and handed to
    ``on_frame(index, seconds into the clip, rows)``; with ``unlit`` also its rows with the mode's lights out (``UNLIT``;
    ``None`` for a mode that has none). ``quality``: other 3D Quality fields than the showcase's
    (``release_media.showcase_snapshot``). ``background``: what lies behind the card;
    ``shadow_color``: the card's own. Returns how many frames the mode was not ready to draw."""
    from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor
    from rendering.quick.visualizer.native_route import waveform_frame_ready
    from tools._native_snapshot_capture import draw, open_capture
    from tools.release_media import showcase_presentation, showcase_snapshot
    from tools.transition_contact_sheet import fixture_images
    from tools.visualizer_replay.driver import replay_clip
    from widgets.spotify_visualizer.backdrop import VisualizerBackdrop
    from widgets.spotify_visualizer.feature_frame import FeatureClip
    from widgets.spotify_visualizer.feature_replay import ProductionLaneEngine

    origin = clip.frames[0].timestamp_us
    times = [(frame.timestamp_us - origin) / 1e6 for frame in clip.frames]
    chosen = [i for i, t in enumerate(times) if start <= t < start + seconds]
    chosen = [i for i in chosen if wanted is None or i in wanted]
    if not chosen:
        raise ValueError(f"{clip.name} has no frame between {start} and {start + seconds} s")
    clip = FeatureClip(clip.name, clip.frames[:chosen[-1] + 1])
    descriptor = get_visualizer_mode_descriptor(mode)
    presentation = showcase_presentation(mode, size, stage_fraction=1.0, shadow_color=shadow_color)
    backdrop = None
    if descriptor.backdrop_setting:
        backdrop = VisualizerBackdrop(identity="light_flicker_fixture", size=size,
                                      rgba=fixture_images(*size)[0].convert("RGBA").resize(size).tobytes())
    held = [0]
    with ExitStack() as scope:
        if mode == "extruded_bubble":
            from tools.visualizer_replay.owner_render_parity import in_process_drift_arena

            scope.enter_context(in_process_drift_arena())
        capture = open_capture(*size, background=background)
        scope.callback(capture.close)

        def on_snapshot(index, snapshot):
            shown = showcase_snapshot(snapshot, presentation, backdrop=backdrop, quality=quality)
            if mode == "waveform_ribbon" and not waveform_frame_ready(shown):      # of the card drawn, not the replay's
                held[0] += 1                       # its history still primes: the product shows the last picture too
                return
            rows = draw(capture, shown, size, mode=mode)
            if not unlit:
                on_frame(index, times[index], rows)
                return
            without = None
            if mode in UNLIT:
                logical = replace(shown.logical, mode_state=UNLIT[mode](shown.logical.mode_state))
                rows = rows.copy()
                without = draw(capture, replace(shown, logical=logical), size, mode=mode)
            on_frame(index, times[index], rows, without)

        framed = ({"viewport_extent": presentation.viewport_extent, "framed_presentation": presentation}
                  if mode == "waveform_ribbon" else {})
        replay_clip(clip, mode, settings=settings, snapshots_at=chosen, on_snapshot=on_snapshot,
                    engine_class=ProductionLaneEngine, **framed)
    return held[0]


def light_of(clip, mode: str, settings: dict, *, start: float, seconds: float, size: tuple[int, int]):
    """(seconds per frame, mean linear colour per frame and cell, the same with the mode's lights out or ``None``) of
    ``clip`` drawn through ``mode``."""
    times: list = []
    cells: list = []
    dark: list = []

    def keep(_index, t, rows, without):
        times.append(t)
        cells.append(cell_means(rows))
        if without is not None:
            dark.append(cell_means(without))

    unready = draw_clip(clip, mode, settings, start=start, seconds=seconds, size=size, on_frame=keep, unlit=True)
    if unready:
        print(f"  {unready} frames were not ready to draw", flush=True)
    if not times:
        raise RuntimeError(f"{clip.name}: {mode} was not ready to draw in any frame from {start} s on")
    return np.asarray(times), np.asarray(cells, np.float32), np.asarray(dark, np.float32) if dark else None


# ------------------------------------------------------------------------------------------------ swings and flashes

def luminance(cells: np.ndarray) -> np.ndarray:
    return cells @ np.asarray((0.2126, 0.7152, 0.0722), np.float32)


def lightness(y: np.ndarray) -> np.ndarray:
    """CIE L* (0..100) of relative luminance."""
    y = np.clip(y, 0.0, 1.0)
    return np.where(y > 216.0 / 24389.0, 116.0 * np.cbrt(y) - 16.0, y * 24389.0 / 27.0)


def windows(values: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    """The mean of ``values`` (frame, row, column) over every placement of a ``size`` (columns, rows) window."""
    table = np.zeros((values.shape[0], values.shape[1] + 1, values.shape[2] + 1), np.float64)
    table[:, 1:, 1:] = values.cumsum(1, dtype=np.float64).cumsum(2)
    w, h = size
    total = table[:, h:, w:] - table[:, :-h, w:] - table[:, h:, :-w] + table[:, :-h, :-w]
    return (total / (w * h)).astype(np.float32)


def around(values: np.ndarray) -> np.ndarray:
    """The mean of the ``LIGHT`` window about every cell (the picture's edge goes on past it)."""
    w, h = LIGHT
    pads = ((0, 0), (h // 2, h - 1 - h // 2), (w // 2, w - 1 - w // 2))
    return windows(np.pad(values, pads, mode="edge"), LIGHT)


def swings(values: np.ndarray, least: float) -> np.ndarray:
    """Where each series of ``values`` (frame, ...) completes a swing of ``least`` or more against its last one: +1 up,
    -1 down, 0 elsewhere. Successive swings of one series oppose each other; smaller wobble is passed over."""
    events = np.zeros(values.shape, np.int8)
    low, high = values[0].copy(), values[0].copy()
    way = np.zeros(values.shape[1:], np.int8)
    for i in range(1, len(values)):
        value = values[i]
        up = (way <= 0) & (value - low >= least)
        down = (way >= 0) & (high - value >= least)
        down &= ~up
        events[i] = up.astype(np.int8) - down.astype(np.int8)
        turned = up | down
        way = np.where(up, 1, np.where(down, -1, way)).astype(np.int8)
        low = np.where(turned, value, np.minimum(low, value))
        high = np.where(turned, value, np.maximum(high, value))
    return events


def red_swings(cells: np.ndarray) -> np.ndarray:
    """``swings`` of saturated red: from a state to one more than ``RED_DISTANCE`` away in u'v', either of them red."""
    small = 0.004                                  # near black has no colour of its own: it reads as the white point
    r, g, b = (cells[..., k] + small for k in range(3))
    x = 0.4124 * r + 0.3576 * g + 0.1805 * b
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = 0.0193 * r + 0.1192 * g + 0.9505 * b
    whole = x + 15.0 * y + 3.0 * z
    chroma = np.stack((4.0 * x / whole, 9.0 * y / whole), axis=-1)
    red = r / (r + g + b) >= RED_SHARE
    events = np.zeros(red.shape, np.int8)
    last, was_red = chroma[0].copy(), red[0].copy()
    for i in range(1, len(red)):
        far = np.hypot(*np.moveaxis(chroma[i] - last, -1, 0)) > RED_DISTANCE
        turned = far & (red[i] | was_red) & (red[i] != was_red)
        events[i] = np.where(turned, np.where(red[i], 1, -1), 0)
        # The state a swing is measured from: the reddest reached since the last swing, else the least red.
        redder = chroma[i][..., 0] > last[..., 0]
        move = turned | np.where(was_red, redder, ~redder)
        last = np.where(move[..., None], chroma[i], last)
        was_red = np.where(turned, red[i], np.where(move, red[i], was_red))
    return events


def together(events, share_of, frames: int) -> np.ndarray:
    """Opposing swings of an area: +1/-1 in the frame the share of its cells that swung that way within the last
    ``frames`` (in every one of ``events``: a cell's own and its light's) comes to ``AREA``, each following an opposing
    one (or the first)."""
    shares = []
    for way in (1, -1):
        recent = np.ones(events[0].shape, np.float32)
        for kind in events:
            left = np.zeros(kind.shape[1:], np.int32)
            for i in range(len(kind)):
                left = np.where(kind[i] == way, frames, np.maximum(left - 1, 0))
                recent[i] *= left > 0
        shares.append(share_of(recent))
    out = np.zeros(shares[0].shape, np.int8)
    last = np.zeros(shares[0].shape[1:], np.int8)
    before = (np.zeros(last.shape, bool),) * 2
    for i in range(len(out)):
        # The moment it comes to that share, not while it stands there: some cells going up beside others going down
        # are one swing each, however many frames both last.
        up, down = shares[0][i] >= AREA, shares[1][i] >= AREA
        fresh_up, fresh_down = up & ~before[0], down & ~before[1]
        before = up, down
        turned = np.where(fresh_up & (last != 1), 1, np.where(fresh_down & (last != -1), -1, 0)).astype(np.int8)
        out[i] = turned
        last = np.where(turned != 0, turned, last)
    return out


def flashes_a_second(events: np.ndarray, times: np.ndarray) -> np.ndarray:
    """Pairs of opposing swings in the one second that ends at each frame (frame, ...): half its swings."""
    count = np.cumsum(events != 0, axis=0, dtype=np.int32)
    first = np.searchsorted(times, times - 1.0, side="right")
    before = np.where((first > 0).reshape((-1,) + (1,) * (events.ndim - 1)), count[np.maximum(first - 1, 0)], 0)
    return (count - before) / 2.0


def still(shown: np.ndarray, unlit: np.ndarray) -> np.ndarray:
    """The luminance of ``shown`` (frame, row, column) if nothing moved: at each place the usual luminance of what
    crosses it without the lights, times what the lights make of it in each frame. While the place is bare, lights or
    none, there is nothing to tell that from and it keeps the last."""
    usual = (unlit ** 2).mean(axis=0) / np.maximum(unlit.mean(axis=0), 1.0e-6)
    times = (shown + BARE) / (unlit + BARE)
    bare = np.maximum(shown, unlit) < 2.0 * BARE
    begins = np.take_along_axis(times, np.argmin(bare, axis=0)[None], axis=0)[0]
    times[0] = np.where(bare[0], begins, times[0])
    for i in range(1, len(times)):
        times[i] = np.where(bare[i], times[i - 1], times[i])
    return np.clip(usual * times, 0.0, 1.0)


def _lights(times: np.ndarray, light: np.ndarray, lit: np.ndarray, step: float) -> dict:
    """What ``light`` (L* by frame and window) does in the windows ``lit``."""
    visible = flashes_a_second(swings(light, VISIBLE_SWING), times)
    settled = times - times[0] >= 1.0
    per_light = visible[settled][:, lit] if settled.any() else visible[:, lit]
    tenth = max(1, round(0.1 / step))
    return {
        # The liveliest light of each moment, over the song: its usual second, its busy one, its worst.
        "usual": float(np.percentile(per_light.max(axis=1), 50)),
        "busy": float(np.percentile(per_light.max(axis=1), 95)),
        "worst": float(per_light.max()),
        # Every light's own seconds.
        "mean": float(per_light.mean()),
        "strong": float(flashes_a_second(swings(light, 2.0 * VISIBLE_SWING), times).max()),
        "rise_frame": float(np.diff(light[:, lit], axis=0).max()),
        "rise_tenth": float((light[tenth:][:, lit] - light[:-tenth][:, lit]).max()),
        "fall_tenth": float((light[:-tenth][:, lit] - light[tenth:][:, lit]).max()),
        # The song's own light: how far a light swings between its quiet and loud moments (slow light is welcome).
        "range": float(np.median(np.percentile(light[:, lit], 95, axis=0) - np.percentile(light[:, lit], 5, axis=0))),
    }


def measure(times: np.ndarray, cells: np.ndarray, unlit: np.ndarray | None = None) -> dict:
    """Every figure of one recording (the module's text says what each is); ``unlit``: the cells with the lights out."""
    step = float(np.median(np.diff(times)))
    y = luminance(cells)
    # A swing whose darker side is 0.80 or more is no flash: above this no swing of FLASH is left to find.
    top = DARK_SIDE + FLASH - 1e-4
    lights = windows(y, LIGHT)
    flash = lambda values: swings(np.minimum(values, top), FLASH)  # noqa: E731
    single = flash(y)
    events = single, flash(around(y))
    red = red_swings(cells), red_swings(np.stack([around(cells[..., k]) for k in range(3)], axis=-1))
    near = max(1, round(TOGETHER_S / step))
    whole = lambda recent: recent.mean(axis=(1, 2))[:, None]       # noqa: E731
    field = lambda recent: windows(recent, FIELD)                  # noqa: E731
    result = {
        "seconds": float(times[-1] - times[0]),
        "general_field": float(flashes_a_second(together(events, field, near), times).max()),
        "red_field": float(flashes_a_second(together(red, field, near), times).max()),
        "general_screen": float(flashes_a_second(together(events, whole, near), times).max()),
        "red_screen": float(flashes_a_second(together(red, whole, near), times).max()),
        "cells_field": float(flashes_a_second(together((single,), field, near), times).max()),
    }
    light = lightness(lights)
    picture = lightness(y.mean(axis=(1, 2)))
    lit = light.max(axis=0) >= 8.0                                 # a window that is dark all song is no light
    if not lit.any():
        lit[:] = True
    result.update({f"light_{key}": value for key, value in _lights(times, light, lit, step).items()})
    result.update({
        "picture_flickers": float(flashes_a_second(swings(picture[:, None], 2.0), times).max()),
        "picture_rise_frame": float(np.diff(picture).max()),
        "picture_low": float(np.percentile(picture, 5)), "picture_high": float(np.percentile(picture, 95)),
    })
    fine = lightness(y)
    inside = fine[:, LIGHT[1] // 2: LIGHT[1] // 2 + light.shape[1], LIGHT[0] // 2: LIGHT[0] // 2 + light.shape[2]]
    result["detail"] = float(np.abs(np.diff(inside - light, axis=0)).mean() / step)
    judged = ("general_field", "red_field", "general_screen", "red_screen")
    if unlit is not None:
        without = luminance(unlit)
        added = flash(still(y, without)), flash(still(around(y), around(without)))
        result["own_field"] = float(flashes_a_second(together(added, field, near), times).max())
        result["own_screen"] = float(flashes_a_second(together(added, whole, near), times).max())
        own = _lights(times, lightness(still(lights, windows(without, LIGHT))), lit, step)
        result.update({f"own_{key}": value for key, value in own.items()})
        judged = ("own_field", "own_screen", "red_field", "red_screen")
    result["verdict"] = "FAIL" if max(result[key] for key in judged) > CEILING else "ok"
    return result


COLUMNS = (
    ("general_field", "gen/field", "{:.1f}"), ("red_field", "red/field", "{:.1f}"),
    ("general_screen", "gen/scrn", "{:.1f}"), ("red_screen", "red/scrn", "{:.1f}"), ("cells_field", "cells", "{:.1f}"),
    ("light_usual", "usual", "{:.1f}"), ("light_busy", "busy", "{:.1f}"), ("light_worst", "worst", "{:.1f}"),
    ("light_mean", "mean", "{:.2f}"), ("light_strong", "strong", "{:.1f}"),
    ("light_rise_frame", "rise/fr", "{:.1f}"), ("light_rise_tenth", "rise/.1s", "{:.1f}"),
    ("light_fall_tenth", "fall/.1s", "{:.1f}"), ("light_range", "range", "{:.0f}"),
    ("picture_flickers", "pic", "{:.1f}"), ("picture_rise_frame", "pic/fr", "{:.1f}"), ("detail", "detail", "{:.0f}"),
)
#: The same of the light alone, for a mode whose lights can be put out.
OWN_COLUMNS = (
    ("own_field", "gen/field", "{:.1f}"), ("own_screen", "gen/scrn", "{:.1f}"), ("red_field", "red/field", "{:.1f}"),
    ("own_usual", "usual", "{:.1f}"), ("own_busy", "busy", "{:.1f}"), ("own_worst", "worst", "{:.1f}"),
    ("own_mean", "mean", "{:.2f}"), ("own_strong", "strong", "{:.1f}"), ("own_rise_frame", "rise/fr", "{:.1f}"),
    ("own_rise_tenth", "rise/.1s", "{:.1f}"), ("own_fall_tenth", "fall/.1s", "{:.1f}"), ("own_range", "range", "{:.0f}"),
)


def report(results: dict) -> str:
    lines = [
        f"flashes a second in the worst second, ceiling {CEILING:.0f}: gen/red over a quarter of a 10 degree field "
        "(WCAG) and of the screen (BT.1702); cells: every cell of the picture for itself, movement and all",
        f"one light, flickers a second of {VISIBLE_SWING:.0f} L* or more: usual, busy (95 %), worst; mean over all "
        f"lights; strong: twice that swing. rise and fall in L* a frame and a tenth of a second.",
        "range: a light's slow and fast swing over the song (L*). pic: the whole picture (2 L*). detail: fine movement, "
        "never a fault.",
    ]
    own = [name for name, result in results.items() if "own_field" in result]
    if own:
        lines += ["", "THE LIGHT ALONE (each frame against itself with the lights out: movement is no part of it)",
                  *_table({name: results[name] for name in own}, OWN_COLUMNS, verdict=True),
                  "", "the whole picture, moving shapes and all"]
    lines += ["" if not own else None, *_table(results, COLUMNS, verdict=not own)]
    return "\n".join(line for line in lines if line is not None)


def _table(results: dict, columns, *, verdict: bool) -> list[str]:
    lines = [f"{'recording':34}" + "".join(f"{name:>10}" for _, name, _ in columns) + ("   verdict" if verdict else "")]
    for name, result in results.items():
        lines.append(f"{name[:34]:34}" + "".join(f"{form.format(result[key]):>10}" for key, _, form in columns)
                     + (f"   {result['verdict']}" if verdict else ""))
    return lines


# ------------------------------------------------------------------------------------------------------- the command

def resolved_settings(mode: str, preset: int, overrides: dict) -> dict:
    """The complete settings of ``mode``'s curated ``preset`` (1-based) with ``overrides`` (stored keys)."""
    from core.settings.visualizer_presets import resolve_visualizer_activation_payload

    activation = resolve_visualizer_activation_payload({"mode": mode, f"preset_{mode}": preset - 1}, mode=mode)
    return {**activation.resolved_config, **overrides}


def sheet(clip, mode: str, settings: dict, moments, size: tuple[int, int], path: Path) -> None:
    """At each of ``moments`` (seconds) ``SHEET_FRAMES`` pictures ``SHEET_STEP_S`` apart, one row each."""
    from PIL import Image

    origin = clip.frames[0].timestamp_us
    times = np.asarray([(frame.timestamp_us - origin) / 1e6 for frame in clip.frames])
    rows = [[int(np.argmin(np.abs(times - (moment + k * SHEET_STEP_S)))) for k in range(SHEET_FRAMES)]
            for moment in moments]
    wanted = {index for row in rows for index in row}
    drawn: dict = {}
    draw_clip(clip, mode, settings, start=0.0, seconds=float(times[-1]) + 1.0, size=size, wanted=wanted,
              on_frame=lambda index, _t, picture: drawn.__setitem__(index, picture[..., :3].copy()))
    blank = np.zeros((size[1], size[0], 3), np.uint8)
    picture = np.concatenate([np.concatenate([drawn.get(index, blank) for index in row], axis=1) for row in rows])
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(picture).save(path)


def _size(value: str) -> tuple[int, int]:
    width, height = value.lower().split("x", 1)
    return int(width), int(height)


def main() -> None:
    from tools import artifact_paths, evidence_media
    from tools.visualizer_replay.vocal_tracking import recordings_folder

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--mode", required=True)
    parser.add_argument("--preset", default="1", help="curated presets, 1-based, comma separated")
    parser.add_argument("--clips", help="recording names, comma separated (default: every recording)")
    parser.add_argument("--recordings", type=Path, help="the recordings folder (default: the working corpus)")
    parser.add_argument("--start", type=float, default=0.0)
    parser.add_argument("--seconds", type=float, default=60.0)
    parser.add_argument("--size", type=_size, default=(480, 270))
    parser.add_argument("--set", action="append", default=[], metavar="KEY=JSON", help="a setting override")
    parser.add_argument("--sheet", help="seconds, comma separated: a still sheet of each clip there, no measurement")
    parser.add_argument("--sheet-size", type=_size, default=(480, 270))
    parser.add_argument("--out", type=artifact_paths.evidence_arg, required=True)
    args = parser.parse_args()

    from tools._native_snapshot_capture import open_capture
    from widgets.spotify_visualizer.feature_frame import load_jsonl

    recordings = args.recordings or recordings_folder()
    names = args.clips.split(",") if args.clips else sorted(path.stem for path in recordings.glob("*.jsonl"))
    overrides = {key: json.loads(value) for key, value in (item.split("=", 1) for item in args.set)}
    evidence_media.redirect_output(args, "out", "light_flicker")              # published by finish()
    args.out.mkdir(parents=True, exist_ok=True)
    open_capture(*(args.sheet_size if args.sheet else args.size)).close()     # the application and its hidden host
    results, series = {}, {}
    for name in names:
        clip = load_jsonl(recordings / f"{name}.jsonl")
        for preset in (int(value) for value in args.preset.split(",")):
            settings = resolved_settings(args.mode, preset, overrides)
            label = f"p{preset} {name}"
            if args.sheet:
                moments = [float(value) for value in args.sheet.split(",")]
                sheet(clip, args.mode, settings, moments, args.sheet_size,
                      args.out / f"{args.mode}_p{preset}_{name}.png")
                continue
            times, cells, unlit = light_of(clip, args.mode, settings, start=args.start, seconds=args.seconds,
                                           size=args.size)
            results[label] = measure(times, cells, unlit)
            if unlit is not None:
                series[f"p{preset}__{name}__unlit"] = unlit.astype(np.float16)
            series[f"p{preset}__{name}__t"], series[f"p{preset}__{name}__cells"] = times, cells.astype(np.float16)
            print(f"{label}: {json.dumps({k: v if isinstance(v, str) else round(v, 2) for k, v in results[label].items()})}",
                  flush=True)
    if results:
        text = report(results)
        head = f"mode {args.mode}, {args.size[0]}x{args.size[1]}, overrides {json.dumps(overrides, sort_keys=True)}"
        (args.out / f"{args.mode}_flicker.txt").write_text(f"{head}\n\n{text}\n", encoding="utf-8")
        (args.out / f"{args.mode}_flicker.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
        np.savez_compressed(args.out / f"{args.mode}_cells.npz", **series)
        print(text)


if __name__ == "__main__":
    from tools import evidence_media

    raise SystemExit(evidence_media.finish(main()))
