"""Spectrum's optional decoration: ghost colour and gradient, fill gradient, gloss, peak caps and the bar pattern.

Inputs are synthetic or the code-owned canonical defaults, never a curated preset (presets are authored, mutable
content). These are the fade envelopes (they advance only on the capture timestamp) and the inputs the capture and
the draw values carry; the per-option pixel renders went with the Python renderer (the native draw is judged by the
stored digests, ``tools/visualizer_replay/native_record_identity.py --store compare``).
"""
from __future__ import annotations

from types import SimpleNamespace


from rendering.gl_programs.spectrum_options import SPECTRUM_PATTERN_ANCHORS, SPECTRUM_PATTERNS
from widgets.spotify_visualizer.spectrum_decor import DECOR_KEYS, FADE_SECONDS, SpectrumDecorFade

WIDTH, HEIGHT = 840, 280
FILL = (0, 0, 255, 255)
BORDER = (255, 0, 0, 255)
COUNT = 12
BARS = tuple(0.25 + 0.04 * i for i in range(COUNT))
PEAKS = tuple(min(1.0, b + 0.25) for b in BARS)

# Distinct test colours for every option (never preset values).
ON = {
    "pattern": {"spectrum_pattern": "Dots", "spectrum_pattern_color": [0, 255, 0, 255],
                "spectrum_pattern_strength": 1.0},
    "ghost_custom": {"spectrum_ghost_color_source": "Custom", "spectrum_ghost_color": [0, 255, 0, 255]},
    "ghost_fill": {"spectrum_ghost_color_source": "Bar Fill"},
    "ghost_gradient": {"spectrum_ghost_gradient": True, "spectrum_ghost_tip_color": [0, 255, 0, 255]},
    "fill_gradient": {"spectrum_fill_gradient": True, "spectrum_fill_tip_color": [0, 255, 0, 255]},
    "gloss": {"spectrum_gloss": 1.0},
    "peak_caps": {"spectrum_peak_caps": True, "spectrum_peak_cap_color": [0, 255, 0, 255]},
}


# ------------------------------------------------------------------------------------------- fades
class Owner(SimpleNamespace):
    pass


def _owner(**values) -> Owner:
    from core.settings.default_contract import require_canonical_default
    owner = Owner(**{"_" + key: require_canonical_default(f"widgets.spotify_visualizer.{key}") for key in DECOR_KEYS})
    for key, value in values.items():
        setattr(owner, "_" + key, value)
    return owner


def test_a_fresh_owner_starts_settled_at_its_settings():
    off = SpectrumDecorFade(_owner()).mixes()
    # The decorations rest off; the rim glow's side envelopes rest at the default Rim Placement's sides.
    rim = {"spectrum_glow_left_mix", "spectrum_glow_right_mix"}
    assert {k: v for k, v in off.items() if k.endswith("_mix") and k not in rim} == dict.fromkeys(
        [k for k in off if k.endswith("_mix") and k not in rim], 0.0)
    assert {off[k] for k in rim} <= {0.0, 1.0} and max(off[k] for k in rim) == 1.0
    on = SpectrumDecorFade(_owner(spectrum_peak_caps=True, spectrum_pattern=SPECTRUM_PATTERNS[2])).mixes()
    assert on["spectrum_peak_caps_mix"] == 1.0 and on["spectrum_pattern_mix"] == 1.0
    assert on["spectrum_pattern_shown"] == SPECTRUM_PATTERNS[2]


def test_a_toggle_fades_on_the_capture_clock_and_settles():
    owner = _owner()
    fade = SpectrumDecorFade(owner)
    assert fade.advance(owner, 10.0) is False
    owner._spectrum_peak_caps = True
    levels, moving = [], []
    t = 10.0
    while t < 10.0 + FADE_SECONDS + 0.2:
        t += 1.0 / 60.0
        moving.append(fade.advance(owner, t))
        levels.append(fade.mixes()["spectrum_peak_caps_mix"])
    assert levels == sorted(levels) and 0.0 < levels[0] < 0.05 and levels[-1] == 1.0
    assert any(0.4 < v < 0.6 for v in levels)                       # a real ramp, not a cut
    assert moving[0] and not moving[-1]
    # The capture timestamp is the only clock: no time passing, no progress.
    owner._spectrum_peak_caps = False
    before = fade.mixes()["spectrum_peak_caps_mix"]
    fade.advance(owner, t)
    assert fade.mixes()["spectrum_peak_caps_mix"] == before == 1.0


def test_a_pattern_change_dips_through_zero_and_off_fades_the_old_pattern_out():
    owner = _owner(spectrum_pattern=SPECTRUM_PATTERNS[1])
    fade = SpectrumDecorFade(owner)
    fade.advance(owner, 0.0)
    owner._spectrum_pattern = SPECTRUM_PATTERNS[3]
    seen, t = [], 0.0
    for _ in range(200):
        t += 1.0 / 60.0
        fade.advance(owner, t)
        mixes = fade.mixes()
        seen.append((mixes["spectrum_pattern_shown"], mixes["spectrum_pattern_mix"]))
    shown = [s for s, _m in seen]
    switch = shown.index(SPECTRUM_PATTERNS[3])
    assert set(shown[:switch]) == {SPECTRUM_PATTERNS[1]}
    assert [m for _s, m in seen[:switch]] == sorted((m for _s, m in seen[:switch]), reverse=True)
    assert seen[switch][1] < 0.05 and seen[-1] == (SPECTRUM_PATTERNS[3], 1.0)
    owner._spectrum_pattern = SPECTRUM_PATTERNS[0]
    fade.advance(owner, t + 0.2)
    assert fade.mixes()["spectrum_pattern_shown"] == SPECTRUM_PATTERNS[3]     # the old pattern fades out
    assert 0.0 < fade.mixes()["spectrum_pattern_mix"] < 1.0
    fade.advance(owner, t + 0.3)
    fade.advance(owner, t + 0.4)
    fade.advance(owner, t + 0.5)
    fade.advance(owner, t + 0.6)
    fade.advance(owner, t + 0.7)
    assert fade.mixes()["spectrum_pattern_mix"] == 0.0


def test_the_production_capture_carries_every_decoration_parameter(qt_app):
    """Spectrum's own capture (production offline replay) publishes the decoration controls and fade levels."""
    from ui.studio.spectrum_recorded_inputs import extract
    from core.settings.default_contract import require_canonical_default
    values = dict(require_canonical_default("widgets.spotify_visualizer"), spectrum_pattern=SPECTRUM_PATTERNS[4])
    captured: list = []
    extract("synthetic:mid", values, seconds=0.3, frames_out=captured)
    parameters = captured[-1][1].mode_state.parameters
    assert set(DECOR_KEYS) <= set(parameters)
    assert parameters["spectrum_pattern_shown"] == SPECTRUM_PATTERNS[4] and parameters["spectrum_pattern_mix"] == 1.0
    assert parameters["spectrum_peak_caps_mix"] == 0.0


# ------------------------------------------------------------------------------------------- renders


def test_an_anchor_change_dips_the_pattern_through_zero():
    owner = _owner(spectrum_pattern=SPECTRUM_PATTERNS[6])
    fade = SpectrumDecorFade(owner)
    fade.advance(owner, 0.0)
    owner._spectrum_pattern_anchor = SPECTRUM_PATTERN_ANCHORS[1]
    fade.advance(owner, 0.2)
    mixes = fade.mixes()
    assert mixes["spectrum_pattern_anchor_shown"] == SPECTRUM_PATTERN_ANCHORS[0] and 0.0 < mixes[
        "spectrum_pattern_mix"] < 1.0
    t = 0.2
    for _ in range(30):
        t += 0.05
        fade.advance(owner, t)
    assert fade.mixes()["spectrum_pattern_anchor_shown"] == SPECTRUM_PATTERN_ANCHORS[1]
    assert fade.mixes()["spectrum_pattern_mix"] == 1.0


# ------------------------------------------------------------------------------------- flags, gradient, rim (7 Nov)
FULL = (1.0,) * COUNT
NARROW = tuple(0.8 for _ in range(37))          # 37 bars across the card: each only a few pixels wide


# ------------------------------------------------------------------------------------------- cost at rest
def test_the_renderer_fetches_every_decoration_input_it_resolves():
    """The native schema is built from the declared decoration inputs (``input_names``): every
    parameter the resolver reads must be in that fetch, or a change to it would go unseen."""
    from rendering.quick.visualizer.implementations import spectrum as owner

    class Recording(dict):
        def __init__(self):
            super().__init__()
            self.read = set()

        def __getitem__(self, key):
            self.read.add(key)
            if key.endswith("_color"):
                return (10, 20, 30, 255)
            if key == "spectrum_pattern_shown":
                return SPECTRUM_PATTERNS[-1]                # a real pattern, so its mix and strength are read
            if key == "spectrum_pattern_anchor_shown":
                return SPECTRUM_PATTERN_ANCHORS[-1]
            return 0.5

    parameters = Recording()
    owner.resolve_spectrum_decor_uniforms(parameters, 1.0)
    assert parameters.read and parameters.read <= set(owner.input_names(source="parameters", decor=True))


# ------------------------------------------------------------------------------------- Bar Fill ghosts (8 Nov)


def test_bar_fill_has_its_own_fade_envelope():
    owner = _owner()
    fade = SpectrumDecorFade(owner)
    fade.advance(owner, 0.0)
    owner._spectrum_ghost_color_source = "Bar Fill"
    fade.advance(owner, 0.05)
    assert 0.0 < fade.mixes()["spectrum_ghost_fill_mix"] < 1.0           # fades in, never pops
    t = 0.05
    for _ in range(30):
        t += 0.05
        fade.advance(owner, t)
    assert fade.mixes()["spectrum_ghost_fill_mix"] == 1.0 and fade.mixes()["spectrum_ghost_custom_mix"] == 0.0


