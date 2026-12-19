"""The stored reactivity baselines (``Docs/Guides/Native_Parity_And_Timing_Proof.md`` section 6): per accepted run of
a mode, layer L's per-input digests and layer P's per-frame pixel hashes per backend, from native-only runs, kept
compressed under ``tools/baselines/reactivity/`` (never shipped: no build or installer script names ``tools``).

Written and read by the two tools that make the digests, never by a tool of its own:

- layer L: ``native_record_identity.py --store capture|compare`` (the product's
  owner ticks, its route delivers to a recording core, and the native module packs the blocks; ``--stored`` selects
  declared material and refuses unselected windows; acceptance P awaits adapter provenance);
- layer P: ``native_stream_player.py --store capture|compare`` (the delivery stream drawn by the native item alone,
  hashes only, on each API; started by the former per run).

**Layout.** One file per mode and layer, and per backend for P: ``<mode>_L.json.xz``, ``<mode>_P_<api>.json.xz``
(LZMA/xz over one JSON document). Acceptance ``runs`` use ``material_key`` (role, recording, window and run),
each with the module that made it (``abi``, ``commit``, ``sha256``) and its take length. A run's columns are one hex
string each, ``DIGEST_BYTES`` per input (BLAKE2b, truncated; an input the native path does not draw holds zeros):

- L: ``record`` (the record the core holds), ``settings`` (the settings JSON the core is given), ``card`` (the card,
  the target sizes and the program variant), ``blocks`` (every pass's packed block, in program order, from the
  module's GPU-free packer) and, for a mode with a geometry arena, ``geometry`` (the arena writes made for the input);
- P: ``hashes`` (each frame's readback); an OpenGL multisampled run also ``repeat`` (a second "before" run, its
  noise floor: OpenGL's multisampled translucent blends differ by a level between identical runs on this driver).

**Compare.** Byte identity on L and on every P run that is single-sampled or on Vulkan. An OpenGL multisampled run is
judged against its stored floor: a frame passes when its hash is either stored run's; the frames that match neither
may number at most twice the floor's (the frames where the two stored runs differ), the guide's 2x margin. The pixel
levels of the guide's rule need the before pixels, which the store does not keep: a run past its floor is a change.
Each run reports its first differing input or frame and the count; a run with a different input count fails.

**Re-baselining** is a lead decision, recorded with its reason in ``reason`` (``--reason``) and in the guide.

**One digest record for either side.** A document names its ``side``: ``native`` (these baselines: what reached the
core) or ``python`` (a cached Python reference, never here; its producer, layer L's cached reference of what the
Python renderer used, went with the Python renderer), and its ``source_key``: None for native runs, which are tied to
their module per run, or the digest of the sources a python document was made from. ``check`` refuses a document of
the other side or another source key (a stale cache). The columns are any per-input digests a producer
names (``L_COLUMNS`` first, in that order, then the rest by name); ``compare_l`` judges any two such column sets, byte
identity per column with the first differing input and a count.
"""
from __future__ import annotations

import hashlib
import json
import lzma
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STORE = ROOT / "tools" / "baselines" / "reactivity"
FORMAT = 1
DIGEST_BYTES = 8
SIDES = ("native", "python")
ZERO = "00" * DIGEST_BYTES
L_COLUMNS = ("record", "settings", "card", "blocks", "geometry")
#: The columns a capture stored before names (format 1) cannot judge: every feature added after it moves them from the
#: first input, even with that feature off (Fast_Reactivity_Baselines.md 11.2). Reported, never judged, until the
#: operator's re-baseline converts the capture.
UNNAMED_NOT_JUDGED = ("settings", "card", "blocks")
NOT_JUDGED_WHY = "the capture predates names (Fast_Reactivity_Baselines.md 11.2): reported, not judged"
RECORD_LAYOUT_WHY = ("the record's layout gained or lost members since the capture (its response view's layout "
                     "fingerprint or schema id is not today's): reported, not judged until the capture is converted")
#: The guide's margin over the two-run noise floor (OpenGL multisampled frames).
FLOOR_MARGIN = 2
#: Accepted speckle (the guide's section 9, "First capture determinism"): modes whose Vulkan draw does not repeat byte
#: for byte at isolated frames, accepted by the operator and never chased. A P run of such a mode passes with at most
#: ``frames`` differing frames when each is isolated (both neighbours equal): a reactivity change carries on over the
#: frames after it, a speckle does not. Every other mode, and every wider difference, stays byte identity.
ACCEPTED_SPECKLE = {
    "waveform_ribbon": {"frames": 2, "why": "1 level at 2 pixels of single frames (input 1406 of the canonical take, "
                        "about 1 play in 4); no synchronisation hazard under validation with shader accesses (8 Dec)"},
}


def speckle_frames(mode: str) -> int:
    """The isolated differing frames ``mode``'s P runs may carry (``ACCEPTED_SPECKLE``); 0 for byte identity."""
    return int(ACCEPTED_SPECKLE.get(mode, {}).get("frames", 0))

# ------------------------------------------------------------------------------------------------- tiers and material
# ``Docs/Guides/Fast_Reactivity_Baselines.md`` sections 3-5 and 8. The recordings and their fixed windows (input
# indices) are the committed manifest's (``tools/recording_corpus.py``); this names which material each mode is judged on.

#: Every native Visualizer mode's tier: 1 high risk, 2 lower risk. A mode not listed is Tier 1 (``tier``): the agent
#: adding a mode never declares it low-risk. A Tier 2 entry needs its recorded decision in ``TIER_DECISIONS``.
TIERS: dict[str, int] = {
    "bubble": 1, "extruded_bubble": 1,
    "devcurve": 2, "extruded_spectrum": 2, "oscilloscope": 2, "shockwave_grid": 2, "spectrum": 2, "sphere": 2,
    "waveform_ribbon": 2,
}
DEFAULT_TIER = 1
DEFERRED_MODES = {
    'sphere': 'Operator 1 Dec: current Sphere reactivity is poor; intentionally unprotected placeholder until it improves.',
}
_TIER2_DECISION = ("Fast_Reactivity_Baselines.md section 3, 30 Nov 2026 (operator): simpler reaction/render path for "
                   "which a lighter permanent fingerprint has proven sufficient")
#: The recorded decision for every mode below Tier 1 (a demotion is a lead/operator decision, never an agent's).
TIER_DECISIONS: dict[str, str] = {mode: _TIER2_DECISION for mode, level in TIERS.items() if level == 2}

#: Each tier's canonical full takes (60 s, cold from input 0) per layer. Tier 1: the three L takes and the Bubble-family
#: P stress take; Tier 2: ``nightsolong_acousticsoft1`` (its regression history). A mode's other canonical take is a
#: recorded lead/operator decision in ``CANONICAL_OVERRIDES``.
CANONICAL: dict[int, dict[str, tuple[str, ...]]] = {
    1: {"L": ("human_heavy1", "nightsolong_acousticsoft1", "1985_loud1"), "P": ("human_heavy1",)},
    2: {"L": ("nightsolong_acousticsoft1",), "P": ("nightsolong_acousticsoft1",)},
}
CANONICAL_OVERRIDES: dict[str, dict[str, tuple[str, ...]]] = {}
CANONICAL_SECONDS = 60.0

#: Explicit admitted P definitions. Each capture starts a separate expanded production owner at input zero.
#: Other modes remain diagnostic until independently admitted; no operator-desktop geometry is inferred.
from tools.visualizer_replay.virtual_display import normalize as _expanded_presentation

P_PRESENTATIONS = {"oscilloscope": _expanded_presentation(
    {"display_pixels": [3840, 2160], "dpr": 1.0, "style": "default"}),
    "extruded_spectrum": _expanded_presentation(
        {"display_pixels": [3840, 2160], "dpr": 1.5, "style": "default"}),
    "waveform_ribbon": _expanded_presentation(
        {"display_pixels": [3840, 2160], "dpr": 1.5, "style": "default"}),
    # Native expanded-owner controls admitted in guide 18.8-18.12; permanent reference gates stay separate.
    "devcurve": _expanded_presentation(
        {"display_pixels": [3840, 2160], "dpr": 1.5, "style": "default"}),
    "spectrum": _expanded_presentation(
        {"display_pixels": [3840, 2160], "dpr": 1.5, "style": "default"}),
    "bubble": _expanded_presentation(
        {"display_pixels": [3840, 2160], "dpr": 1.5, "style": "default"}),
    # All 192 High Neon tuples have observed native controls (guide 18.11).
    "shockwave_grid": _expanded_presentation(
        {"display_pixels": [3840, 2160], "dpr": 1.5, "style": "default"}),
    # Frozen EB fixture and four distinct branch controls have native proof (guide 18.12).
    "extruded_bubble": _expanded_presentation(
        {"display_pixels": [3840, 2160], "dpr": 1.5, "style": "default"})}

FIXTURE_FOLDER = STORE / "settings"
#: The frozen acceptance fixtures (section 8; never presets). A mode without one is fingerprinted on the code-defined
#: ``owner_render_parity.VARIANTS["a"]`` (``CODE_VARIANT``). Oscilloscope: Cobalt Terminal, operator 30 Nov.
FIXTURES: dict[str, str] = {
    "bubble": "bubble_tier1_fixture.json",
    "extruded_bubble": "extruded_bubble_tier1_fixture.json",
    "oscilloscope": "oscilloscope_tier2_fixture.json",
    "extruded_spectrum": "extruded_spectrum_tier2_fixture.json",
    "shockwave_grid": "shockwave_grid_tier2_fixture.json",
    "waveform_ribbon": "waveform_tier2_fixture.json",
    "devcurve": "devcurve_tier2_fixture.json",
    "spectrum": "spectrum_tier2_fixture.json",
}
CODE_VARIANT = "a"


class Sentinel(tuple):
    """One branch sentinel (section 4.3): ``name``, ``run`` (``conventions_identity.mode_runs``' key suffix, or a
    ``:scene3d_detail=<tier>`` render tier), the manifest ``window`` it uses (recording, window name) and its
    ``layers``."""
    __slots__ = ()

    def __new__(cls, name: str, run: str, window: tuple[str, str], layers: tuple[str, ...]):
        return super().__new__(cls, (name, run, tuple(window), tuple(layers)))

    name = property(lambda self: self[0])
    run = property(lambda self: self[1])
    window = property(lambda self: self[2])
    layers = property(lambda self: self[3])


_EB_SENTINEL_WINDOW = ("human_heavy1", "branch_sentinel")
#: The short branch sentinels per mode. Extruded Bubble's replace its old 30 s runs on two songs (28 Nov, the lead's
#: cut): variant b and the three materially distinct Choice offers (L and P: each changes the frame runtime or the
#: packed values as well as pixels). Acceptance quality is High only (operator, 1 Dec); lower-quality captures
#: are outside this scope. Oscilloscope's Glow off changes both delivered fields and its native program.
SENTINELS: dict[str, tuple[Sentinel, ...]] = {
    # Candidate: literal finite High representatives; native aggregate gate remains open (guide18.11).
    "shockwave_grid": (
        Sentinel('neon_glow0_sky0_off_marks0_lines0_reflection0_origin_stored', ':neon_glow0_sky0_off_marks0_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_off_marks0_lines0_reflection0_origin_whole', ':neon_glow0_sky0_off_marks0_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_off_marks0_lines0_reflection1_origin_stored', ':neon_glow0_sky0_off_marks0_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_off_marks0_lines0_reflection1_origin_whole', ':neon_glow0_sky0_off_marks0_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_off_marks0_lines1_reflection0_origin_stored', ':neon_glow0_sky0_off_marks0_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_off_marks0_lines1_reflection0_origin_whole', ':neon_glow0_sky0_off_marks0_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_off_marks0_lines1_reflection1_origin_stored', ':neon_glow0_sky0_off_marks0_lines1_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_off_marks0_lines1_reflection1_origin_whole', ':neon_glow0_sky0_off_marks0_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_off_marks1_lines0_reflection0_origin_stored', ':neon_glow0_sky0_off_marks1_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_off_marks1_lines0_reflection0_origin_whole', ':neon_glow0_sky0_off_marks1_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_off_marks1_lines0_reflection1_origin_stored', ':neon_glow0_sky0_off_marks1_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_off_marks1_lines0_reflection1_origin_whole', ':neon_glow0_sky0_off_marks1_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_off_marks1_lines1_reflection0_origin_stored', ':neon_glow0_sky0_off_marks1_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_off_marks1_lines1_reflection0_origin_whole', ':neon_glow0_sky0_off_marks1_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_off_marks1_lines1_reflection1_origin_stored', ':neon_glow0_sky0_off_marks1_lines1_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_off_marks1_lines1_reflection1_origin_whole', ':neon_glow0_sky0_off_marks1_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_body_marks0_lines0_reflection0_origin_stored', ':neon_glow0_sky0_body_marks0_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_body_marks0_lines0_reflection0_origin_whole', ':neon_glow0_sky0_body_marks0_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_body_marks0_lines0_reflection1_origin_stored', ':neon_glow0_sky0_body_marks0_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_body_marks0_lines0_reflection1_origin_whole', ':neon_glow0_sky0_body_marks0_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_body_marks0_lines1_reflection0_origin_stored', ':neon_glow0_sky0_body_marks0_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_body_marks0_lines1_reflection0_origin_whole', ':neon_glow0_sky0_body_marks0_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_body_marks0_lines1_reflection1_origin_stored', ':neon_glow0_sky0_body_marks0_lines1_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_body_marks0_lines1_reflection1_origin_whole', ':neon_glow0_sky0_body_marks0_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_body_marks1_lines0_reflection0_origin_stored', ':neon_glow0_sky0_body_marks1_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_body_marks1_lines0_reflection0_origin_whole', ':neon_glow0_sky0_body_marks1_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_body_marks1_lines0_reflection1_origin_stored', ':neon_glow0_sky0_body_marks1_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_body_marks1_lines0_reflection1_origin_whole', ':neon_glow0_sky0_body_marks1_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_body_marks1_lines1_reflection0_origin_stored', ':neon_glow0_sky0_body_marks1_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_body_marks1_lines1_reflection0_origin_whole', ':neon_glow0_sky0_body_marks1_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_body_marks1_lines1_reflection1_origin_stored', ':neon_glow0_sky0_body_marks1_lines1_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_body_marks1_lines1_reflection1_origin_whole', ':neon_glow0_sky0_body_marks1_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_rays_marks0_lines0_reflection0_origin_stored', ':neon_glow0_sky0_rays_marks0_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_rays_marks0_lines0_reflection0_origin_whole', ':neon_glow0_sky0_rays_marks0_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_rays_marks0_lines0_reflection1_origin_stored', ':neon_glow0_sky0_rays_marks0_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_rays_marks0_lines0_reflection1_origin_whole', ':neon_glow0_sky0_rays_marks0_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_rays_marks0_lines1_reflection0_origin_stored', ':neon_glow0_sky0_rays_marks0_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_rays_marks0_lines1_reflection0_origin_whole', ':neon_glow0_sky0_rays_marks0_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_rays_marks0_lines1_reflection1_origin_stored', ':neon_glow0_sky0_rays_marks0_lines1_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_rays_marks0_lines1_reflection1_origin_whole', ':neon_glow0_sky0_rays_marks0_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_rays_marks1_lines0_reflection0_origin_stored', ':neon_glow0_sky0_rays_marks1_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_rays_marks1_lines0_reflection0_origin_whole', ':neon_glow0_sky0_rays_marks1_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_rays_marks1_lines0_reflection1_origin_stored', ':neon_glow0_sky0_rays_marks1_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_rays_marks1_lines0_reflection1_origin_whole', ':neon_glow0_sky0_rays_marks1_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_rays_marks1_lines1_reflection0_origin_stored', ':neon_glow0_sky0_rays_marks1_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_rays_marks1_lines1_reflection0_origin_whole', ':neon_glow0_sky0_rays_marks1_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_rays_marks1_lines1_reflection1_origin_stored', ':neon_glow0_sky0_rays_marks1_lines1_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky0_rays_marks1_lines1_reflection1_origin_whole', ':neon_glow0_sky0_rays_marks1_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_off_marks0_lines0_reflection0_origin_stored', ':neon_glow0_sky1_off_marks0_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_off_marks0_lines0_reflection0_origin_whole', ':neon_glow0_sky1_off_marks0_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_off_marks0_lines0_reflection1_origin_stored', ':neon_glow0_sky1_off_marks0_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_off_marks0_lines0_reflection1_origin_whole', ':neon_glow0_sky1_off_marks0_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_off_marks0_lines1_reflection0_origin_stored', ':neon_glow0_sky1_off_marks0_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_off_marks0_lines1_reflection0_origin_whole', ':neon_glow0_sky1_off_marks0_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_off_marks0_lines1_reflection1_origin_stored', ':neon_glow0_sky1_off_marks0_lines1_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_off_marks0_lines1_reflection1_origin_whole', ':neon_glow0_sky1_off_marks0_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_off_marks1_lines0_reflection0_origin_stored', ':neon_glow0_sky1_off_marks1_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_off_marks1_lines0_reflection0_origin_whole', ':neon_glow0_sky1_off_marks1_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_off_marks1_lines0_reflection1_origin_stored', ':neon_glow0_sky1_off_marks1_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_off_marks1_lines0_reflection1_origin_whole', ':neon_glow0_sky1_off_marks1_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_off_marks1_lines1_reflection0_origin_stored', ':neon_glow0_sky1_off_marks1_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_off_marks1_lines1_reflection0_origin_whole', ':neon_glow0_sky1_off_marks1_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_off_marks1_lines1_reflection1_origin_stored', ':neon_glow0_sky1_off_marks1_lines1_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_off_marks1_lines1_reflection1_origin_whole', ':neon_glow0_sky1_off_marks1_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_body_marks0_lines0_reflection0_origin_stored', ':neon_glow0_sky1_body_marks0_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_body_marks0_lines0_reflection0_origin_whole', ':neon_glow0_sky1_body_marks0_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_body_marks0_lines0_reflection1_origin_stored', ':neon_glow0_sky1_body_marks0_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_body_marks0_lines0_reflection1_origin_whole', ':neon_glow0_sky1_body_marks0_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_body_marks0_lines1_reflection0_origin_stored', ':neon_glow0_sky1_body_marks0_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_body_marks0_lines1_reflection0_origin_whole', ':neon_glow0_sky1_body_marks0_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_body_marks0_lines1_reflection1_origin_stored', ':neon_glow0_sky1_body_marks0_lines1_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_body_marks0_lines1_reflection1_origin_whole', ':neon_glow0_sky1_body_marks0_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_body_marks1_lines0_reflection0_origin_stored', ':neon_glow0_sky1_body_marks1_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_body_marks1_lines0_reflection0_origin_whole', ':neon_glow0_sky1_body_marks1_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_body_marks1_lines0_reflection1_origin_stored', ':neon_glow0_sky1_body_marks1_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_body_marks1_lines0_reflection1_origin_whole', ':neon_glow0_sky1_body_marks1_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_body_marks1_lines1_reflection0_origin_stored', ':neon_glow0_sky1_body_marks1_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_body_marks1_lines1_reflection0_origin_whole', ':neon_glow0_sky1_body_marks1_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_body_marks1_lines1_reflection1_origin_stored', ':neon_glow0_sky1_body_marks1_lines1_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_body_marks1_lines1_reflection1_origin_whole', ':neon_glow0_sky1_body_marks1_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_rays_marks0_lines0_reflection0_origin_stored', ':neon_glow0_sky1_rays_marks0_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_rays_marks0_lines0_reflection0_origin_whole', ':neon_glow0_sky1_rays_marks0_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_rays_marks0_lines0_reflection1_origin_stored', ':neon_glow0_sky1_rays_marks0_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_rays_marks0_lines0_reflection1_origin_whole', ':neon_glow0_sky1_rays_marks0_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_rays_marks0_lines1_reflection0_origin_stored', ':neon_glow0_sky1_rays_marks0_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_rays_marks0_lines1_reflection0_origin_whole', ':neon_glow0_sky1_rays_marks0_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_rays_marks0_lines1_reflection1_origin_stored', ':neon_glow0_sky1_rays_marks0_lines1_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_rays_marks0_lines1_reflection1_origin_whole', ':neon_glow0_sky1_rays_marks0_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_rays_marks1_lines0_reflection0_origin_stored', ':neon_glow0_sky1_rays_marks1_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_rays_marks1_lines0_reflection0_origin_whole', ':neon_glow0_sky1_rays_marks1_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_rays_marks1_lines0_reflection1_origin_stored', ':neon_glow0_sky1_rays_marks1_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_rays_marks1_lines0_reflection1_origin_whole', ':neon_glow0_sky1_rays_marks1_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_rays_marks1_lines1_reflection0_origin_stored', ':neon_glow0_sky1_rays_marks1_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_rays_marks1_lines1_reflection0_origin_whole', ':neon_glow0_sky1_rays_marks1_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_rays_marks1_lines1_reflection1_origin_stored', ':neon_glow0_sky1_rays_marks1_lines1_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow0_sky1_rays_marks1_lines1_reflection1_origin_whole', ':neon_glow0_sky1_rays_marks1_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_off_marks0_lines0_reflection0_origin_stored', ':neon_glow1_sky0_off_marks0_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_off_marks0_lines0_reflection0_origin_whole', ':neon_glow1_sky0_off_marks0_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_off_marks0_lines0_reflection1_origin_stored', ':neon_glow1_sky0_off_marks0_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_off_marks0_lines0_reflection1_origin_whole', ':neon_glow1_sky0_off_marks0_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_off_marks0_lines1_reflection0_origin_stored', ':neon_glow1_sky0_off_marks0_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_off_marks0_lines1_reflection0_origin_whole', ':neon_glow1_sky0_off_marks0_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_off_marks0_lines1_reflection1_origin_stored', ':neon_glow1_sky0_off_marks0_lines1_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_off_marks0_lines1_reflection1_origin_whole', ':neon_glow1_sky0_off_marks0_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_off_marks1_lines0_reflection0_origin_stored', ':neon_glow1_sky0_off_marks1_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_off_marks1_lines0_reflection0_origin_whole', ':neon_glow1_sky0_off_marks1_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_off_marks1_lines0_reflection1_origin_stored', ':neon_glow1_sky0_off_marks1_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_off_marks1_lines0_reflection1_origin_whole', ':neon_glow1_sky0_off_marks1_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_off_marks1_lines1_reflection0_origin_stored', ':neon_glow1_sky0_off_marks1_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_off_marks1_lines1_reflection0_origin_whole', ':neon_glow1_sky0_off_marks1_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_off_marks1_lines1_reflection1_origin_stored', ':neon_glow1_sky0_off_marks1_lines1_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_off_marks1_lines1_reflection1_origin_whole', ':neon_glow1_sky0_off_marks1_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_body_marks0_lines0_reflection0_origin_stored', ':neon_glow1_sky0_body_marks0_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_body_marks0_lines0_reflection0_origin_whole', ':neon_glow1_sky0_body_marks0_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_body_marks0_lines0_reflection1_origin_stored', ':neon_glow1_sky0_body_marks0_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_body_marks0_lines0_reflection1_origin_whole', ':neon_glow1_sky0_body_marks0_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_body_marks0_lines1_reflection0_origin_stored', ':neon_glow1_sky0_body_marks0_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_body_marks0_lines1_reflection0_origin_whole', ':neon_glow1_sky0_body_marks0_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_body_marks0_lines1_reflection1_origin_stored', ':neon_glow1_sky0_body_marks0_lines1_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_body_marks0_lines1_reflection1_origin_whole', ':neon_glow1_sky0_body_marks0_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_body_marks1_lines0_reflection0_origin_stored', ':neon_glow1_sky0_body_marks1_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_body_marks1_lines0_reflection0_origin_whole', ':neon_glow1_sky0_body_marks1_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_body_marks1_lines0_reflection1_origin_stored', ':neon_glow1_sky0_body_marks1_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_body_marks1_lines0_reflection1_origin_whole', ':neon_glow1_sky0_body_marks1_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_body_marks1_lines1_reflection0_origin_stored', ':neon_glow1_sky0_body_marks1_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_body_marks1_lines1_reflection0_origin_whole', ':neon_glow1_sky0_body_marks1_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_body_marks1_lines1_reflection1_origin_stored', ':neon_glow1_sky0_body_marks1_lines1_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_body_marks1_lines1_reflection1_origin_whole', ':neon_glow1_sky0_body_marks1_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_rays_marks0_lines0_reflection0_origin_stored', ':neon_glow1_sky0_rays_marks0_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_rays_marks0_lines0_reflection0_origin_whole', ':neon_glow1_sky0_rays_marks0_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_rays_marks0_lines0_reflection1_origin_stored', ':neon_glow1_sky0_rays_marks0_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_rays_marks0_lines0_reflection1_origin_whole', ':neon_glow1_sky0_rays_marks0_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_rays_marks0_lines1_reflection0_origin_stored', ':neon_glow1_sky0_rays_marks0_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_rays_marks0_lines1_reflection0_origin_whole', ':neon_glow1_sky0_rays_marks0_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_rays_marks0_lines1_reflection1_origin_stored', ':neon_glow1_sky0_rays_marks0_lines1_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_rays_marks0_lines1_reflection1_origin_whole', ':neon_glow1_sky0_rays_marks0_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_rays_marks1_lines0_reflection0_origin_stored', ':neon_glow1_sky0_rays_marks1_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_rays_marks1_lines0_reflection0_origin_whole', ':neon_glow1_sky0_rays_marks1_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_rays_marks1_lines0_reflection1_origin_stored', ':neon_glow1_sky0_rays_marks1_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_rays_marks1_lines0_reflection1_origin_whole', ':neon_glow1_sky0_rays_marks1_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_rays_marks1_lines1_reflection0_origin_stored', ':neon_glow1_sky0_rays_marks1_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_rays_marks1_lines1_reflection0_origin_whole', ':neon_glow1_sky0_rays_marks1_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_rays_marks1_lines1_reflection1_origin_stored', ':neon_glow1_sky0_rays_marks1_lines1_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky0_rays_marks1_lines1_reflection1_origin_whole', ':neon_glow1_sky0_rays_marks1_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_off_marks0_lines0_reflection0_origin_stored', ':neon_glow1_sky1_off_marks0_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_off_marks0_lines0_reflection0_origin_whole', ':neon_glow1_sky1_off_marks0_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_off_marks0_lines0_reflection1_origin_stored', ':neon_glow1_sky1_off_marks0_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_off_marks0_lines0_reflection1_origin_whole', ':neon_glow1_sky1_off_marks0_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_off_marks0_lines1_reflection0_origin_stored', ':neon_glow1_sky1_off_marks0_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_off_marks0_lines1_reflection0_origin_whole', ':neon_glow1_sky1_off_marks0_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_off_marks0_lines1_reflection1_origin_stored', ':neon_glow1_sky1_off_marks0_lines1_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_off_marks0_lines1_reflection1_origin_whole', ':neon_glow1_sky1_off_marks0_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_off_marks1_lines0_reflection0_origin_stored', ':neon_glow1_sky1_off_marks1_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_off_marks1_lines0_reflection0_origin_whole', ':neon_glow1_sky1_off_marks1_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_off_marks1_lines0_reflection1_origin_stored', ':neon_glow1_sky1_off_marks1_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_off_marks1_lines0_reflection1_origin_whole', ':neon_glow1_sky1_off_marks1_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_off_marks1_lines1_reflection0_origin_stored', ':neon_glow1_sky1_off_marks1_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_off_marks1_lines1_reflection0_origin_whole', ':neon_glow1_sky1_off_marks1_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_off_marks1_lines1_reflection1_origin_stored', ':neon_glow1_sky1_off_marks1_lines1_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_off_marks1_lines1_reflection1_origin_whole', ':neon_glow1_sky1_off_marks1_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_body_marks0_lines0_reflection0_origin_stored', ':neon_glow1_sky1_body_marks0_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_body_marks0_lines0_reflection0_origin_whole', ':neon_glow1_sky1_body_marks0_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_body_marks0_lines0_reflection1_origin_stored', ':neon_glow1_sky1_body_marks0_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_body_marks0_lines0_reflection1_origin_whole', ':neon_glow1_sky1_body_marks0_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_body_marks0_lines1_reflection0_origin_stored', ':neon_glow1_sky1_body_marks0_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_body_marks0_lines1_reflection0_origin_whole', ':neon_glow1_sky1_body_marks0_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_body_marks0_lines1_reflection1_origin_stored', ':neon_glow1_sky1_body_marks0_lines1_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_body_marks0_lines1_reflection1_origin_whole', ':neon_glow1_sky1_body_marks0_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_body_marks1_lines0_reflection0_origin_stored', ':neon_glow1_sky1_body_marks1_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_body_marks1_lines0_reflection0_origin_whole', ':neon_glow1_sky1_body_marks1_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_body_marks1_lines0_reflection1_origin_stored', ':neon_glow1_sky1_body_marks1_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_body_marks1_lines0_reflection1_origin_whole', ':neon_glow1_sky1_body_marks1_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_body_marks1_lines1_reflection0_origin_stored', ':neon_glow1_sky1_body_marks1_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_body_marks1_lines1_reflection0_origin_whole', ':neon_glow1_sky1_body_marks1_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_body_marks1_lines1_reflection1_origin_stored', ':neon_glow1_sky1_body_marks1_lines1_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_body_marks1_lines1_reflection1_origin_whole', ':neon_glow1_sky1_body_marks1_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_rays_marks0_lines0_reflection0_origin_stored', ':neon_glow1_sky1_rays_marks0_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_rays_marks0_lines0_reflection0_origin_whole', ':neon_glow1_sky1_rays_marks0_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_rays_marks0_lines0_reflection1_origin_stored', ':neon_glow1_sky1_rays_marks0_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_rays_marks0_lines0_reflection1_origin_whole', ':neon_glow1_sky1_rays_marks0_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_rays_marks0_lines1_reflection0_origin_stored', ':neon_glow1_sky1_rays_marks0_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_rays_marks0_lines1_reflection0_origin_whole', ':neon_glow1_sky1_rays_marks0_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_rays_marks0_lines1_reflection1_origin_whole', ':neon_glow1_sky1_rays_marks0_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_rays_marks1_lines0_reflection0_origin_stored', ':neon_glow1_sky1_rays_marks1_lines0_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_rays_marks1_lines0_reflection0_origin_whole', ':neon_glow1_sky1_rays_marks1_lines0_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_rays_marks1_lines0_reflection1_origin_stored', ':neon_glow1_sky1_rays_marks1_lines0_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_rays_marks1_lines0_reflection1_origin_whole', ':neon_glow1_sky1_rays_marks1_lines0_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_rays_marks1_lines1_reflection0_origin_stored', ':neon_glow1_sky1_rays_marks1_lines1_reflection0_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_rays_marks1_lines1_reflection0_origin_whole', ':neon_glow1_sky1_rays_marks1_lines1_reflection0_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_rays_marks1_lines1_reflection1_origin_stored', ':neon_glow1_sky1_rays_marks1_lines1_reflection1_origin_stored', ("human_heavy1", "neon_branch"), ("L", "P")),
        Sentinel('neon_glow1_sky1_rays_marks1_lines1_reflection1_origin_whole', ':neon_glow1_sky1_rays_marks1_lines1_reflection1_origin_whole', ("human_heavy1", "neon_branch"), ("L", "P")),
    ),
    "waveform_ribbon": (
        Sentinel("waveform_stages", "", ("anything_mixed2", "waveform_stages"), ("L", "P")),
    ),
    "extruded_spectrum": (
        Sentinel('es_smooth0_none_reflection0_ghost1', ':es_smooth0_none_reflection0_ghost1', ("human_heavy1", "es_branch"), ("L", "P")),
        Sentinel('es_smooth0_none_reflection1_ghost0', ':es_smooth0_none_reflection1_ghost0', ("human_heavy1", "es_branch"), ("L", "P")),
        Sentinel('es_smooth0_none_reflection1_ghost1', ':es_smooth0_none_reflection1_ghost1', ("human_heavy1", "es_branch"), ("L", "P")),
        Sentinel('es_smooth0_opaque_reflection0_ghost0', ':es_smooth0_opaque_reflection0_ghost0', ("human_heavy1", "es_branch"), ("L", "P")),
        Sentinel('es_smooth0_opaque_reflection0_ghost1', ':es_smooth0_opaque_reflection0_ghost1', ("human_heavy1", "es_branch"), ("L", "P")),
        Sentinel('es_smooth0_opaque_reflection1_ghost0', ':es_smooth0_opaque_reflection1_ghost0', ("human_heavy1", "es_branch"), ("L", "P")),
        Sentinel('es_smooth0_opaque_reflection1_ghost1', ':es_smooth0_opaque_reflection1_ghost1', ("human_heavy1", "es_branch"), ("L", "P")),
        Sentinel('es_smooth0_translucent_reflection0_ghost0', ':es_smooth0_translucent_reflection0_ghost0', ("human_heavy1", "es_branch"), ("L", "P")),
        Sentinel('es_smooth0_translucent_reflection0_ghost1', ':es_smooth0_translucent_reflection0_ghost1', ("human_heavy1", "es_branch"), ("L", "P")),
        Sentinel('es_smooth0_translucent_reflection1_ghost0', ':es_smooth0_translucent_reflection1_ghost0', ("human_heavy1", "es_branch"), ("L", "P")),
        Sentinel('es_smooth0_translucent_reflection1_ghost1', ':es_smooth0_translucent_reflection1_ghost1', ("human_heavy1", "es_branch"), ("L", "P")),
        Sentinel('es_smooth1_none_reflection0_ghost1', ':es_smooth1_none_reflection0_ghost1', ("human_heavy1", "es_branch"), ("L", "P")),
        Sentinel('es_smooth1_none_reflection1_ghost0', ':es_smooth1_none_reflection1_ghost0', ("human_heavy1", "es_branch"), ("L", "P")),
        Sentinel('es_smooth1_none_reflection1_ghost1', ':es_smooth1_none_reflection1_ghost1', ("human_heavy1", "es_branch"), ("L", "P")),
        Sentinel('es_smooth1_opaque_reflection0_ghost0', ':es_smooth1_opaque_reflection0_ghost0', ("human_heavy1", "es_branch"), ("L", "P")),
        Sentinel('es_smooth1_opaque_reflection0_ghost1', ':es_smooth1_opaque_reflection0_ghost1', ("human_heavy1", "es_branch"), ("L", "P")),
        Sentinel('es_smooth1_opaque_reflection1_ghost0', ':es_smooth1_opaque_reflection1_ghost0', ("human_heavy1", "es_branch"), ("L", "P")),
        Sentinel('es_smooth1_translucent_reflection0_ghost0', ':es_smooth1_translucent_reflection0_ghost0', ("human_heavy1", "es_branch"), ("L", "P")),
        Sentinel('es_smooth1_translucent_reflection0_ghost1', ':es_smooth1_translucent_reflection0_ghost1', ("human_heavy1", "es_branch"), ("L", "P")),
        Sentinel('es_smooth1_translucent_reflection1_ghost0', ':es_smooth1_translucent_reflection1_ghost0', ("human_heavy1", "es_branch"), ("L", "P")),
        Sentinel('es_smooth1_translucent_reflection1_ghost1', ':es_smooth1_translucent_reflection1_ghost1', ("human_heavy1", "es_branch"), ("L", "P")),
    ),
    "bubble": (
        Sentinel("glow_brightness", ":bubble_particle_glow_brightness=4", ("human_heavy1", "bubble_branch"), ("L", "P")),
    ),
    "oscilloscope": (
        Sentinel("glow_off", ":osc_glow=0", ("nightsolong_acousticsoft1", "osc_glow_off"), ("L", "P")),
    ),
    "extruded_bubble": (
        Sentinel("variant_b", ":b", _EB_SENTINEL_WINDOW, ("L", "P")),
        Sentinel("deep_light", ":eb_deep_light", _EB_SENTINEL_WINDOW, ("L", "P")),
        Sentinel("emission_geometry_0", ":extruded_bubble_emission_geometry=0", _EB_SENTINEL_WINDOW, ("L", "P")),
        Sentinel("lighting_coverage_0", ":extruded_bubble_lighting_coverage=0", _EB_SENTINEL_WINDOW, ("L", "P")),
    ),
}
#: The sole acceptance quality (operator, 1 Dec), explicit so the judged program never depends on the machine's GPU.
CANONICAL_DETAIL = "High"
#: A sentinel run that selects a 3D Detail tier (the capture tools' support for it is section 17 C).
TIER_RUN = ":scene3d_detail="


def tier(mode: str) -> int:
    """``mode``'s tier; a mode not in ``TIERS`` is Tier 1."""
    return int(TIERS.get(mode, DEFAULT_TIER))


def tier_problems(modes=None) -> list[str]:
    """Every tier entry that breaks the policy: a mode below Tier 1 without a recorded decision, a tier other than
    1 or 2, or (``modes``: the native modes) a native mode with no explicit tier."""
    found = [f"{mode}: tier {level} is not 1 or 2" for mode, level in TIERS.items() if level not in (1, 2)]
    found += [f"{mode}: Tier {level} without a recorded decision" for mode, level in TIERS.items()
              if level != DEFAULT_TIER and not TIER_DECISIONS.get(mode)]
    found += [f"{mode}: no explicit tier" for mode in (modes or ()) if mode not in TIERS]
    return found


def fixture(mode: str) -> Path | None:
    """``mode``'s acceptance fixture file, or None for the code-defined ``CODE_VARIANT``."""
    name = FIXTURES.get(mode)
    return None if name is None else FIXTURE_FOLDER / name


def fixture_identity(mode: str) -> dict:
    """What a baseline header records of the settings it was judged on: the fixture's name and SHA-256, or the code
    variant."""
    file = fixture(mode)
    if file is None:
        return {"code_variant": CODE_VARIANT}
    return {"fixture": file.name, "sha256": hashlib.sha256(file.read_bytes()).hexdigest()}


def canonical(mode: str) -> dict[str, tuple[str, ...]]:
    return dict(CANONICAL_OVERRIDES.get(mode) or CANONICAL[tier(mode)])


def material(mode: str, manifest: dict | None = None) -> list[dict]:
    """Every piece of ``mode``'s permanent proof material, fixed: the canonical full takes, each manifest window that
    names the mode (role ``window:<name>``, or ``challenge:<name>`` on a challenge recording) and the branch
    sentinels. Each: role, recording, window (None for a full take), start_input/length (None while a window is
    declared but not selected), layers, run."""
    from tools import recording_corpus as corpus

    manifest = corpus.load_manifest() if manifest is None else manifest
    entries = corpus.admitted(manifest)
    out: list[dict] = []
    for layer, takes in canonical(mode).items():
        for take in takes:
            found = next((m for m in out if m["role"] == "canonical" and m["recording"] == take), None)
            if found is None:
                out.append({"role": "canonical", "recording": take, "window": None, "start_input": 0,
                            "length": None, "layers": [layer], "run": ""})
            else:
                found["layers"].append(layer)
    sentinel_windows = {s.window for s in SENTINELS.get(mode, ())}
    for name, entry in sorted(entries.items()):
        challenge = any(str(role).endswith("challenge") for role in entry.get("roles", ()))
        for window_name, spec in sorted((entry.get("windows") or {}).items()):
            if mode not in (spec.get("modes") or {}) or (name, window_name) in sentinel_windows:
                continue
            out.append({"role": f"{'challenge' if challenge else 'window'}:{window_name}", "recording": name,
                        "window": window_name, "start_input": spec.get("start_input"), "length": spec.get("length"),
                        "layers": list(spec["modes"][mode]), "run": ""})
    for sentinel in SENTINELS.get(mode, ()):
        recording, window_name = sentinel.window
        spec = (entries.get(recording, {}).get("windows") or {}).get(window_name) or {}
        out.append({"role": f"branch:{sentinel.name}", "recording": recording, "window": window_name,
                    "start_input": spec.get("start_input"), "length": spec.get("length"),
                    "layers": list(sentinel.layers), "run": sentinel.run})
    return out


def material_problems(mode: str, manifest: dict | None = None) -> list[str]:
    """What stops ``mode``'s material from being judged: a recording not admitted, a window the manifest does not
    define (or defines past the recording's end), a sentinel window that does not name the mode, or a layer the
    window does not declare for it. A declared window with no ``start_input`` yet is reported as undefined."""
    from tools import recording_corpus as corpus

    manifest = corpus.load_manifest() if manifest is None else manifest
    entries = corpus.admitted(manifest)
    found = []
    for item in material(mode, manifest):
        entry = entries.get(item["recording"])
        label = f"{mode} {item['role']} on {item['recording']}"
        if entry is None:
            found.append(f"{label}: not an admitted recording")
            continue
        if item["window"] is None:
            continue
        spec = (entry.get("windows") or {}).get(item["window"])
        if spec is None:
            found.append(f"{label}: window {item['window']!r} not in the manifest")
            continue
        if item["start_input"] is None:
            found.append(f"{label}: window {item['window']!r} declared, not yet selected")
        elif not (0 <= int(item["start_input"]) and int(item["start_input"]) + int(item["length"])
                  <= int(entry["inputs"])):
            found.append(f"{label}: window {item['window']!r} lies outside the recording's {entry['inputs']} inputs")
        declared = (spec.get("modes") or {}).get(mode)
        if declared is None:
            found.append(f"{label}: window {item['window']!r} does not name {mode}")
        elif set(item["layers"]) - set(declared):
            found.append(f"{label}: layers {sorted(set(item['layers']) - set(declared))} not declared for {mode}")
    return found


def _eb_variants() -> dict[tuple, str]:
    """Extruded Bubble's program within the operator's High-only acceptance scope, in ``variant_of``'s shape (samples,
    Kelp Habitat, Atmosphere). The Kelp Habitat and Atmosphere are Vulkan-only scene options that leave the bubbles'
    reactions as they are (the scene round them and the glass's lighting), so their programs are outside reactivity
    acceptance and the scope is the program without them."""
    from rendering.gl_programs.scene3d import scene3d_detail, scene_samples
    return {(int(scene_samples(scene3d_detail(CANONICAL_DETAIL), at_least=1)), False, False): CANONICAL_DETAIL}


def _eb_variant_of_configuration(configuration) -> tuple:
    from types import SimpleNamespace
    from rendering.quick.visualizer.native_route import GENERIC_MODE_PROGRAM_VARIANTS
    from widgets.spotify_visualizer.config_applier import extruded_bubble_parameters
    from tools.visualizer_replay.reactivity_settings import projected_presentation

    parameters = extruded_bubble_parameters(projected_presentation(configuration))
    if parameters['scene3d_detail'] != configuration.presentation.scene3d_detail:
        raise Refused('extruded_bubble: presentation parameter projection changed quality')
    snapshot = SimpleNamespace(logical=SimpleNamespace(mode_state=SimpleNamespace(parameters=parameters)))
    variant_of, _build = GENERIC_MODE_PROGRAM_VARIANTS['extruded_bubble']
    return variant_of(snapshot)


def _bubble_variants() -> dict[bool | None, str]:
    return {None: 'Glow Brightness at 1', True: 'Glow Brightness above 1'}


def _bubble_variant_of_configuration(configuration) -> bool | None:
    """The program the production selector picks for the presentation parameters this configuration resolves to."""
    from types import SimpleNamespace
    from rendering.quick.visualizer.native_route import GENERIC_MODE_PROGRAM_VARIANTS
    from widgets.spotify_visualizer import config_applier
    from widgets.spotify_visualizer.render_state import BubbleFrame, freeze_render_fields
    from tools.visualizer_replay.reactivity_settings import projected_presentation

    try:
        parameters = config_applier.spec_mode_parameters(projected_presentation(configuration), 'bubble')
    except AttributeError as error:
        raise Refused('bubble: incomplete presentation parameter projection') from error
    snapshot = SimpleNamespace(logical=SimpleNamespace(mode_state=BubbleFrame(parameters=freeze_render_fields(parameters))))
    return GENERIC_MODE_PROGRAM_VARIANTS['bubble'][0](snapshot)


def _osc_variants() -> dict[bool, str]:
    return {False: 'Glow off', True: 'Glow on'}


def _osc_variant_of_configuration(configuration) -> bool:
    """Apply and capture the production presentation parameters before selecting a program."""
    from types import SimpleNamespace
    from rendering.quick.visualizer.native_route import GENERIC_MODE_PROGRAM_VARIANTS
    from widgets.spotify_visualizer import config_applier
    from tools.visualizer_replay.reactivity_settings import projected_presentation

    state = projected_presentation(configuration)
    try:
        parameters = config_applier.spec_mode_parameters(state, 'oscilloscope')
    except AttributeError as error:
        raise Refused('oscilloscope: incomplete presentation parameter projection') from error
    if parameters.get('osc_glow') != configuration.visualizer['osc_glow']:
        raise Refused('oscilloscope: presentation parameter projection changed Glow')
    snapshot = SimpleNamespace(logical=SimpleNamespace(mode_state=SimpleNamespace(parameters=parameters)))
    variant_of, _build = GENERIC_MODE_PROGRAM_VARIANTS['oscilloscope']
    return variant_of(snapshot)


def _es_variants() -> dict[tuple, str]:
    """Every reachable High ES tuple, including two skipped transparent negative controls."""
    from itertools import product
    from rendering.gl_programs.scene3d import scene3d_detail, scene_samples

    detail = scene3d_detail(CANONICAL_DETAIL)
    tier = scene_samples(detail)
    samples = sorted({tier, min(1, tier)})                  # Smooth Edges on and off (8 Dec: no factor)
    return {(sample, bars, reflection, ghost):
            ('transparent negative: no material draw' if bars is None and not reflection and not ghost else
             f'{bars or "no base bars"}; reflection {reflection}; ghost {ghost}')
            for sample, bars, reflection, ghost in product(samples, ('opaque', 'translucent', None),
                                                           (False, True), (False, True))}


def _es_variant_of_configuration(configuration) -> tuple:
    """Capture actual applied ES parameters/style before calling its production snapshot predicate."""
    from types import SimpleNamespace
    from rendering.quick.visualizer.native_route import GENERIC_MODE_PROGRAM_VARIANTS
    from tools.visualizer_replay.reactivity_settings import projected_capture_host
    from widgets.spotify_visualizer import config_applier
    from widgets.spotify_visualizer.logical_frame_capture import _base_extras, _common_style

    mode = 'extruded_spectrum'
    if configuration.presentation.mode != mode or configuration.presentation.scene3d_detail != CANONICAL_DETAIL:
        raise Refused('extruded_spectrum: coverage requires its explicit High presentation')
    try:
        host = projected_capture_host(configuration)
        parameters = _base_extras(host, mode, None)
        parameters.update(config_applier.extruded_spectrum_parameters(host))
        style = _common_style(host)
        source = configuration.visualizer
        if parameters['scene3d_detail'] != configuration.presentation.scene3d_detail:
            raise ValueError('quality changed')
        for key in ('extruded_spectrum_smooth_edges', 'extruded_spectrum_colouring', 'extruded_spectrum_reflection'):
            if parameters[key] != source[key]:
                raise ValueError(f'{key} changed')
        for suffix in ('ghosting_enabled', 'ghost_alpha'):
            if parameters[f'spectrum_{suffix}'] != source[f'extruded_spectrum_{suffix}']:
                raise ValueError(f'{suffix} changed')
        fill = config_applier._color_or_none(source['extruded_spectrum_bar_fill_color'])
        border = config_applier._color_or_none(source['extruded_spectrum_bar_border_color'])
        border = config_applier._with_alpha_f(border, source['extruded_spectrum_bar_border_opacity'])
        if tuple(style['fill_color']) != fill or tuple(style['border_color']) != border:
            raise ValueError('bar colour/opacity changed')
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise Refused(f'extruded_spectrum: incomplete or changed frame parameter/style projection: {error}') from error
    snapshot = SimpleNamespace(logical=SimpleNamespace(mode_state=SimpleNamespace(parameters=parameters),
        common=SimpleNamespace(style=style, bar_count=host._bar_count)))
    variant_of, _build = GENERIC_MODE_PROGRAM_VARIANTS[mode]
    return variant_of(snapshot)


#: ES's all-reachable partition is diagnostic; only material-required variants enter positive L/P admission.
def _es_skipped_variants() -> dict[tuple, str]:
    from rendering.native.extruded_spectrum_program import pass_names

    return {variant: meaning for variant, meaning in _es_variants().items() if not pass_names(variant)}


def _es_material_variants() -> dict[tuple, str]:
    skipped = _es_skipped_variants()
    return {variant: meaning for variant, meaning in _es_variants().items() if variant not in skipped}


def _neon_variants() -> dict[tuple, str]:
    """High Neon tuples with the production sun/rays dependency; terrain presence is a static authored fact."""
    from itertools import product
    from rendering.gl_programs.scene3d import scene3d_detail, scene_samples

    samples = int(scene_samples(scene3d_detail(CANONICAL_DETAIL)))
    return {(samples, glow, sky, sun, rays, marks, lines, reflection, grown):
            f'glow {glow}; sky {sky}; body {sun}; rays {rays}; marks {marks}; lines {lines}; '
            f'reflection {reflection}; terrain delta {grown}'
            for glow, sky, (sun, rays), marks, lines, reflection, grown in product(
                (False, True), (False, True), ((False, False), (True, False), (True, True)),
                (False, True), (False, True), (False, True), (False, True))}


def _neon_variant_of_configuration(configuration) -> tuple:
    """Capture the actual applied terrain/renderer parameters before the registered Neon snapshot predicate."""
    from types import SimpleNamespace
    from rendering.gl_programs.heightfield import heightfield_origin, normalize_heightfield
    from rendering.quick.visualizer.native_route import GENERIC_MODE_PROGRAM_VARIANTS
    from tools.visualizer_replay.reactivity_settings import projected_presentation
    from widgets.spotify_visualizer.config_applier import shockwave_grid_parameters

    mode = 'shockwave_grid'
    if configuration.presentation.mode != mode or configuration.presentation.scene3d_detail != CANONICAL_DETAIL:
        raise Refused('shockwave_grid: coverage requires its explicit High presentation')
    try:
        parameters = shockwave_grid_parameters(projected_presentation(configuration))
        source = configuration.visualizer
        if parameters['scene3d_detail'] != configuration.presentation.scene3d_detail:
            raise ValueError('quality changed')
        for key in ('shockwave_grid_glow', 'shockwave_grid_sky_enabled', 'shockwave_grid_sun_enabled',
                    'shockwave_grid_sun_rays_enabled', 'shockwave_grid_sun_rays_strength',
                    'shockwave_grid_wire_display', 'shockwave_grid_water_lines', 'shockwave_grid_water_reflection'):
            if parameters[key] != source[key]:
                raise ValueError(f'{key} changed')
        # A static persisted origin selects the real overlay owner; never synthesize a delta or grow at replay.
        terrain = normalize_heightfield(source['shockwave_grid_terrain'])
        grown = heightfield_origin(terrain) != (0, 0, terrain['size'] - 1)
        if (parameters['shockwave_grid_terrain'].get('delta') is not None) != grown:
            raise ValueError('authored terrain origin/delta presence changed')
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise Refused(f'shockwave_grid: incomplete or changed frame parameter projection: {error}') from error
    snapshot = SimpleNamespace(logical=SimpleNamespace(mode_state=SimpleNamespace(parameters=parameters)))
    variant_of, _build = GENERIC_MODE_PROGRAM_VARIANTS[mode]
    return variant_of(snapshot)


def _waveform_variants() -> dict[tuple, str]:
    """The sole reachable code-owned backdrop, at full rate; stages and fixed samples are not program axes. The
    references draw with VRS off (the 3D Quality toggle's other program): a coarse rate is lossy and the device's,
    so a reference holds on every device."""
    from core.waveform_ribbon_scene import Recipe

    return {(tuple(float(c) for c in Recipe().environment.backdrop), False): 'production compiler backdrop, full rate'}


def _waveform_variant_of_configuration(configuration) -> tuple:
    from types import SimpleNamespace
    from rendering.quick.visualizer.native_route import GENERIC_MODE_PROGRAM_VARIANTS
    from tools.visualizer_replay.reactivity_settings import projected_waveform_configuration

    mode = 'waveform_ribbon'
    if configuration.presentation.mode != mode or configuration.presentation.scene3d_detail != CANONICAL_DETAIL:
        raise Refused('waveform_ribbon: coverage requires its explicit High presentation')
    try:
        compiled = projected_waveform_configuration(configuration)
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise Refused(f'waveform_ribbon: incomplete or changed frame configuration projection: {error}') from error
    # References draw at full rate (``_waveform_variants``): the frame's resolved VRS toggle off.
    snapshot = SimpleNamespace(logical=SimpleNamespace(mode_state=SimpleNamespace(scene=compiled.base,
                                                                                  parameters={'scene3d_vrs': False})))
    variant_of, _build = GENERIC_MODE_PROGRAM_VARIANTS[mode]
    return variant_of(snapshot)


#: Per mode with several native programs (``native_route.GENERIC_MODE_PROGRAM_VARIANTS``): material-required High variants
#: build -> its meaning, and the variant resolved acceptance settings select. This is settings reachability, not
#: proof that a native pass drew; material admission still requires observed draw controls. A mode without an entry
#: is not enumerated: ``uncovered_variants`` fails closed for it.
VARIANT_ENUMERATORS = {
    "bubble": (_bubble_variants, _bubble_variant_of_configuration),
    "extruded_bubble": (_eb_variants, _eb_variant_of_configuration),
    "oscilloscope": (_osc_variants, _osc_variant_of_configuration),
    "extruded_spectrum": (_es_material_variants, _es_variant_of_configuration),
    "shockwave_grid": (_neon_variants, _neon_variant_of_configuration),
    "waveform_ribbon": (_waveform_variants, _waveform_variant_of_configuration),
}


def uncovered_variants(mode: str) -> list[str]:
    """Material-required High variants not reached by actual resolved canonical/sentinel settings.

    A multi-program mode without an enumerator fails closed. Settings reachability
    alone does not admit missing material or establish per-pass draw coverage. ES's two transparent skipped
    tuples are separately exposed by _es_skipped_variants and verified by CPU schema controls, never P baselines.
    """
    from rendering.quick.visualizer.native_route import GENERIC_MODE_PROGRAM_VARIANTS

    if mode not in GENERIC_MODE_PROGRAM_VARIANTS:
        return []
    enumerate_variants = VARIANT_ENUMERATORS.get(mode)
    if enumerate_variants is None:
        return [f"{mode}: program variants not enumerated"]
    from tools.visualizer_replay.reactivity_settings import resolved_configuration

    every, of_configuration = enumerate_variants
    reached = {of_configuration(resolved_configuration(mode))}
    reached |= {of_configuration(resolved_configuration(mode, s.run)) for s in SENTINELS.get(mode, ())}
    return [f"{mode}: variant {variant} ({meaning}) has no sentinel" for variant, meaning in every().items()
            if variant not in reached]


#: The acceptance P backend; routine OpenGL proof is retired for the new material.
P_APIS: dict[str, tuple[str, ...]] = {mode: ("vulkan",) for mode in TIERS}


def digest(*parts: bytes | str) -> str:
    """The stored digest of ``parts`` (each length-prefixed, so a boundary cannot move), hex."""
    h = hashlib.blake2b(digest_size=DIGEST_BYTES)
    for part in parts:
        data = part.encode("utf-8") if isinstance(part, str) else bytes(part)
        h.update(len(data).to_bytes(8, "little"))
        h.update(data)
    return h.hexdigest()


def short(full_hex: str | None) -> str:
    """A full pixel hash (the player's sha256) as stored: its first ``DIGEST_BYTES``; an undrawn frame, zeros."""
    return ZERO if not full_hex else str(full_hex)[:2 * DIGEST_BYTES]


def variant_label(run: str) -> str:
    """``conventions_identity.mode_runs``' key suffix as the store names it: "" is a, ":b" b, an offer its key."""
    return "a" if not run else run.lstrip(":")


def run_key(take: str, run: str = "", placement: str = "display") -> str:
    return f"{take}|{variant_label(run)}|{placement}"


def material_key(item: dict) -> str:
    """Stable, collision-free identity including the manifest window and its material role."""
    return json.dumps([item['role'], item['recording'], item['window'], item['run']], separators=(',', ':'))


def select_material(mode: str, *, recording: str | None = None, window: str | None = None,
                    role: str | None = None, run: str | None = None, all_material: bool = False,
                    layers: tuple[str, ...] = ('L',), manifest: dict | None = None) -> list[dict]:
    """Resolve only declared material; unselected or ambiguous windows are never guessed."""
    if mode in DEFERRED_MODES:
        raise Refused(DEFERRED_MODES[mode])
    items = [m for m in material(mode, manifest) if set(m['layers']) & set(layers)]
    if not all_material:
        items = [m for m in items if m['recording'] == recording and m['window'] == window
                 and (role is None or m['role'] == role) and m['run'] == (run or '')]
        if len(items) != 1:
            raise Refused(f"material selection matched {len(items)} entries; name the recording, window, role and run")
    if not items:
        raise Refused('no material is declared for the requested layers')
    from tools import recording_corpus as corpus
    entries = corpus.admitted(manifest)
    for item in items:
        entry = entries.get(item['recording'])
        if entry is None:
            raise Refused(f"{item['recording']}: recording is not admitted")
        if item['window'] is not None:
            spec = (entry.get('windows') or {}).get(item['window'])
            start, length = item['start_input'], item['length']
            if (not spec or start is None or not isinstance(start, int) or not isinstance(length, int)
                    or start < 0 or length <= 0 or start + length > entry['inputs']):
                raise Refused(f"{item['recording']} {item['window']}: window missing, unselected or out of bounds")
            declared = (spec.get('modes') or {}).get(mode, ())
            if set(item['layers']) - set(declared):
                raise Refused(f"{item['recording']} {item['window']}: material layers are not admitted")
    return items


def path(mode: str, layer: str, api: str | None = None, store: Path | None = None) -> Path:
    folder = Path(store) if store is not None else STORE
    name = f"{mode}_{layer}" if layer == "L" else f"{mode}_{layer}_{api}"
    return folder / f"{name}.json.xz"


class StaleStore(ValueError):
    """A stored document of another side or source key than the run asks for (a stale cache, or the wrong file)."""


def load(file: Path) -> dict:
    with lzma.open(Path(file), "rt", encoding="utf-8") as stream:
        document = json.load(stream)
    if document.get("format") != FORMAT:
        raise ValueError(f"{file}: stored format {document.get('format')!r}, this tool reads {FORMAT}")
    document.setdefault("side", "native")
    document.setdefault("source_key", None)
    return document


#: The graphics API a store without a ``drawn_on`` field was drawn under: every store made before the identity run
#: started the Vulkan backend (19 Dec) came from the OpenGL route, which draws the Vulkan-only controls off.
OLD_DRAWN_ON = "opengl"


def check(document: dict, *, side: str = "native", source_key: str | None = None,
          drawn_on: str | None = None) -> dict:
    """``document`` if it is ``side``'s, made from ``source_key``; else ``StaleStore`` (never judged against).
    ``drawn_on``: the graphics API the run that reads or writes it draws its settings under (``quick_backend_api``);
    a store made under the other one holds other settings (Vulkan-only controls drawn off or at their value), so it is
    refused with ``BackendMismatch``. A store without the field was made on ``OLD_DRAWN_ON``."""
    found = (document.get("side", "native"), document.get("source_key"))
    if found != (side, source_key):
        raise StaleStore(f"the store holds side {found[0]!r} from sources {found[1]!r}, "
                         f"this run is side {side!r} from sources {source_key!r}")
    if drawn_on is not None:
        made = document.get("drawn_on") or OLD_DRAWN_ON
        if made != drawn_on:
            raise BackendMismatch(
                f"the store was drawn under {made} (settings {'with the Vulkan-only controls off' if made == 'opengl' else 'with the Vulkan-only controls at their stored values'}"
                f"{'; every store without a drawn_on field is OpenGL-made' if not document.get('drawn_on') else ''}), "
                f"this run draws under {drawn_on}: re-capture it under {drawn_on} (the re-baseline), or run with "
                f"--backend {made} to compare it as it was made")
    return document


def save(file: Path, document: dict) -> int:
    """Write ``document`` (xz, preset 9 extreme); its size in bytes."""
    file = Path(file)
    file.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(document, sort_keys=True, separators=(",", ":"))
    data = lzma.compress(text.encode("utf-8"), preset=9 | lzma.PRESET_EXTREME)
    temporary = file.with_suffix(file.suffix + ".tmp")
    temporary.write_bytes(data)
    temporary.replace(file)
    return len(data)


def module_identity(info: dict, module_dir: Path | None) -> dict:
    """The module a run was made on: its ABI, the commit its build manifest names, and its pyd's sha256."""
    found = {"abi": info.get("abi")}
    manifest = Path(module_dir) / "remote_build_manifest.json" if module_dir is not None else None
    if manifest is not None and manifest.is_file():
        built = json.loads(manifest.read_text(encoding="utf-8"))
        found["commit"] = built.get("commit")
        entries = [(name, entry) for name, entry in (built.get("files") or {}).items() if name.endswith(".pyd")]
        if len(entries) != 1:
            raise ValueError(f"{manifest}: expected exactly one native module")
        name, entry = entries[0]
        artifact = Path(module_dir) / Path(name).name
        actual = hashlib.sha256(artifact.read_bytes()).hexdigest()
        if actual != entry.get("sha256"):
            raise ValueError(f"{artifact}: SHA-256 differs from the build manifest")
        found["sha256"] = actual
    return found


def store_run(file: Path, *, mode: str, layer: str, api: str | None, key: str, entry: dict,
              reason: str | None = None, side: str = "native", source_key: str | None = None,
              drawn_on: str | None = None) -> int:
    """Put one run into ``file`` (created if missing), replacing a run of the same key; the file's size. A file holds
    one mode, layer, backend, side and source key (``check``)."""
    if side not in SIDES or (side == "python") != (source_key is not None):
        raise ValueError(f"side {side!r} with source key {source_key!r}: a python side needs its sources' key, "
                         "a native side has none")
    file = Path(file)
    document = load(file) if file.is_file() else {"format": FORMAT, "mode": mode, "layer": layer, "api": api,
                                                    "side": side, "source_key": source_key,
                                                    "digest_bytes": DIGEST_BYTES, "runs": {}}
    if drawn_on is not None and not document.get("runs") and "drawn_on" not in document:
        document["drawn_on"] = drawn_on          # a new store's first run names the API its settings were drawn under
    if document["mode"] != mode or document["layer"] != layer or document.get("api") != api:
        raise ValueError(f"{file} holds {document['mode']} {document['layer']} {document.get('api')}, "
                         f"not {mode} {layer} {api}")
    check(document, side=side, source_key=source_key, drawn_on=drawn_on)
    entry = dict(entry, stored=time.strftime("%Y-%m-%d %H:%M:%S"))
    if reason:
        entry["reason"] = reason
    document["runs"][key] = entry
    return save(file, document)


def split(column: str) -> list[str]:
    width = 2 * DIGEST_BYTES
    return [column[i:i + width] for i in range(0, len(column), width)]


def _first_and_count(old: list[str], new: list[str]) -> tuple[int | None, int]:
    differing = [i for i, (a, b) in enumerate(zip(old, new)) if a != b]
    return (differing[0] if differing else None), len(differing)


def column_names(*column_sets) -> list[str]:
    """Every column named in ``column_sets``: ``L_COLUMNS`` first, in their order, then the rest by name."""
    names = set().union(*(set(c) for c in column_sets))
    return [n for n in L_COLUMNS if n in names] + sorted(names - set(L_COLUMNS))


def record_layout_unchanged(stored: dict, mode: str | None) -> bool:
    """Whether ``mode``'s record layout is the one the capture digested: its stored response view names the layout
    fingerprint and schema id, which a feature that adds state changes."""
    view = stored.get("response_view") or {}
    if mode is None or not view:
        return False
    from core.visualizer_engine.native_schema import schema_for_mode

    schema = schema_for_mode(mode)
    return view.get("layout_fingerprint") == schema.layout.fingerprint() and view.get("schema_id") == schema.schema_id


def not_judged(stored: dict, mode: str | None) -> dict[str, str]:
    """The columns a stored run cannot judge, each with why: none once it names what it digested; for a format 1
    capture ``UNNAMED_NOT_JUDGED``, and the record when its layout changed since the capture (11.2)."""
    if stored.get("names"):
        return {}
    why = {name: NOT_JUDGED_WHY for name in UNNAMED_NOT_JUDGED}
    if not record_layout_unchanged(stored, mode):
        why["record"] = RECORD_LAYOUT_WHY
    return why


def judged_columns(stored: dict, mode: str | None = None) -> set[str] | None:
    """The columns a stored run judges: every one (None) once it names what it digested, else its columns but
    ``not_judged``'s (a format 1 capture: the geometry, and the record while its layout is the captured one)."""
    if stored.get("names"):
        return None
    skipped = not_judged(stored, mode)
    return {name for name in stored.get("columns", {}) if name not in skipped}


def compare_l(stored: dict, columns: dict[str, list[str]], mode: str | None = None) -> dict:
    """A run's per-input columns against a stored run's (either side's): byte identity on every column either names;
    a column only one names differs at every input. A capture stored before names judges only ``judged_columns``;
    the others are reported under ``not_judged`` with why (``mode`` decides whether its record layout is unchanged).
    Without ``mode`` (a run against a run of today's code, not a capture) every column is judged."""
    inputs = int(stored["inputs"])
    counts = {name: len(values) for name, values in columns.items()}
    result: dict = {"inputs": [inputs, max(counts.values(), default=0)], "columns": {}}
    skipped = {} if mode is None else not_judged(stored, mode)
    differing: set[int] = set()
    for name in column_names(stored["columns"], columns):
        old = split(stored["columns"].get(name, ""))
        new = list(columns.get(name, ()))
        first, count = _first_and_count(old, new)
        if len(old) != len(new):
            count += abs(len(old) - len(new))
            first = min(len(old), len(new)) if first is None else first
        if name in skipped:
            result.setdefault("not_judged", {})[name] = {"first": first, "count": count, "why": skipped[name]}
            continue
        result["columns"][name] = {"first": first, "count": count}
        differing.update(i for i, (a, b) in enumerate(zip(old, new)) if a != b)
        if len(old) != len(new):
            differing.update(range(min(len(old), len(new)), max(len(old), len(new))))
    result["first_differing_input"] = min(differing) if differing else None
    result["differing_inputs"] = len(differing)
    # A run none of whose columns this capture can judge is no judge (never identical): it waits for its conversion.
    result["nothing_judged"] = not result["columns"]
    result["identical"] = not differing and inputs == result["inputs"][1] and inputs > 0 and bool(result["columns"])
    return result


def isolated(differing: list[int]) -> bool:
    """Whether no two of the sorted frame indices ``differing`` are neighbours (each one's neighbours are equal)."""
    return all(b - a > 1 for a, b in zip(differing, differing[1:]))


def compare_p(stored: dict, hashes: list[str], *, speckle: int = 0) -> dict:
    """A native-only layer P run's frame hashes against its stored run: byte identity, or for an OpenGL
    multisampled run (``repeat`` stored) the two-run floor with the guide's margin. ``speckle``
    (``speckle_frames``): up to that many isolated differing frames are accepted speckle, reported and passed."""
    old = split(stored["hashes"])
    new = [short(h) if h is None or len(h) != 2 * DIGEST_BYTES else h for h in hashes]
    repeat = split(stored["repeat"]) if stored.get("repeat") else None
    result: dict = {"frames": [len(old), len(new)], "rule": "byte identity" if repeat is None else "noise floor"}
    if repeat is None:
        differing = [i for i, (a, b) in enumerate(zip(old, new)) if a != b]
        result.update(first_differing_frame=differing[0] if differing else None, differing_frames=len(differing))
        accepted = bool(differing) and len(differing) <= speckle and isolated(differing)
        if speckle:
            result.update(rule="byte identity, accepted speckle", speckle_allowed=speckle,
                          accepted_speckle_frames=differing if accepted else [])
        result["pass"] = (not differing or accepted) and len(old) == len(new) and any(h != ZERO for h in new)
        return result
    floor = sum(1 for a, b in zip(old, repeat) if a != b)
    outside = [i for i, (a, b, c) in enumerate(zip(old, repeat, new)) if c != a and c != b]
    differing = [i for i, (a, c) in enumerate(zip(old, new)) if a != c]
    result.update(floor_frames=floor, allowed=FLOOR_MARGIN * floor, outside_floor=len(outside),
                  first_outside_frame=outside[0] if outside else None, differing_frames=len(differing),
                  first_differing_frame=differing[0] if differing else None)
    result["pass"] = (len(outside) <= FLOOR_MARGIN * floor and len(old) == len(new)
                      and any(h != ZERO for h in new))
    # A floor whose margin covers every frame cannot fail: such a run is no judge (Vulkan's byte identity is).
    result["vacuous"] = FLOOR_MARGIN * floor >= len(old)
    return result


def vacuous(stored_p: dict) -> bool:
    """A stored OpenGL multisampled P run whose margin over its two-run floor covers every frame: it cannot fail, so
    it judges nothing (``compare_p``'s ``vacuous``)."""
    if not stored_p.get("repeat"):
        return False
    old = split(stored_p["hashes"])
    floor = sum(1 for a, b in zip(old, split(stored_p["repeat"])) if a != b)
    return FLOOR_MARGIN * floor >= len(old)


#: A stored-baseline invocation estimated past this needs ``full`` (``--full``): the whole set runs once, at the end
#: of an optimisation pass; a check during one is one take the change can touch.
FULL_LIMIT_S = 600.0


class Refused(ValueError):
    """A stored-baseline invocation the tools will not start; its message says why and what to run instead."""


class BackendMismatch(Refused):
    """A store drawn under the other graphics API than this run's (``check``'s ``drawn_on``)."""


class NoJudge(Refused):
    """A run that cannot judge anything: a backend outside the mode's ``P_APIS``, or a stored floor run that is
    ``vacuous``."""


class TooCostly(Refused):
    """Past ``FULL_LIMIT_S`` (or of unknown cost) without ``full``."""


def _stored_runs(file: Path) -> dict:
    return check(load(file))["runs"] if Path(file).is_file() else {}


def refuse_unjudged(mode: str, action: str, keys, apis, store: Path | None = None) -> None:
    """``NoJudge`` for a P backend the mode is not judged on, or (compare) a stored run on it that is ``vacuous``."""
    judged = P_APIS.get(mode, ())
    for api in apis:
        if api not in judged:
            raise NoJudge(f"{mode}'s {api} P cannot judge a change (its runs are judged on {', '.join(judged)}): "
                          f"run P on --apis {' '.join(judged)}")
        if action == "compare":
            stored = _stored_runs(path(mode, "P", api, store))
            for key in keys:
                if key in stored and vacuous(stored[key]):
                    raise NoJudge(f"{mode} {key} {api}: its stored two-run floor covers every frame, so it cannot "
                                  "fail: not run")


def estimate(mode: str, action: str, runs, layers, apis, store: Path | None = None) -> dict:
    """Selected ordinary L, independent expanded delivery CPU and API render costs (capture renders twice).

    Old projected-P/l_wall_s measurements cannot estimate the new owner run. Unknown components keep total unknown.
    """
    files = {"L": _stored_runs(path(mode, "L", store=store))} if "L" in layers else {}
    if "P" in layers:
        from tools.visualizer_replay.virtual_display import METHOD

        for api in apis:
            compatible = {}
            for key, entry in _stored_runs(path(mode, "P", api, store)).items():
                presentation = (entry.get('render') or {}).get('presentation')
                if (isinstance(presentation, dict) and presentation.get('method') == METHOD
                        and (mode not in P_PRESENTATIONS or presentation == P_PRESENTATIONS[mode])):
                    compatible[key] = entry
            files[api] = compatible

    def rate(stored: dict) -> float | None:
        timed = [(r["wall_s"], r.get("seconds")) for r in stored.values() if r.get("wall_s") and r.get("seconds")]
        return sum(w for w, _s in timed) / sum(s for _w, s in timed) if timed else None

    rates = {name: rate(stored) for name, stored in files.items()}
    deliveries = {}
    for name, stored in files.items():
        if name != 'L':
            for key, entry in stored.items():
                if entry.get('delivery_wall_s') is not None:
                    deliveries.setdefault(key, {'wall_s': entry['delivery_wall_s'], 'seconds': entry.get('seconds')})
    if "P" in layers:
        files['delivery_cpu'] = deliveries
        rates['delivery_cpu'] = rate(deliveries)
    plan: dict = {"mode": mode, "action": action, "layers": list(layers), "apis": list(apis) if "P" in layers else [],
                  "runs": [], "total_s": 0.0, "limit_s": FULL_LIMIT_S}
    for item in runs:
        structured = isinstance(item, dict)
        if structured:
            take, run, seconds = item['recording'], item['run'], item['_seconds']
            key = material_key(item)
            active = set(item['layers']) & set(layers)
        else:
            take, run, seconds = item
            key = run_key(take, run)
            active = set(layers)
        parts: dict = {}
        for name, stored in files.items():
            if (name == 'L' and 'L' not in active) or (name != 'L' and 'P' not in active):
                continue
            measured = (stored.get(key) or {}).get("wall_s")
            if measured is None and rates[name] is not None:
                measured = rates[name] * float(seconds)
            draws = 2 if action == "capture" and name in ("opengl", "vulkan") else 1
            parts[name] = None if measured is None else round(draws * float(measured), 1)
        total = None if None in parts.values() else round(sum(parts.values()), 1)
        plan["runs"].append({"key": key, "take": take, "run": run, "seconds": seconds, "parts_s": parts,
                             "total_s": total, "window": item.get('window') if structured else None,
                             "role": item.get('role') if structured else None,
                             "admitted_layers": item['layers'] if structured else list(layers)})
        plan["total_s"] = None if total is None or plan["total_s"] is None else round(plan["total_s"] + total, 1)
    return plan


def describe(plan: dict) -> str:
    """The runs an invocation will make and their estimated minutes."""
    lines = [f"[BASELINE] {plan['mode']} {plan['action']} {'+'.join(plan['layers'])}"
             + (f" on {', '.join(plan['apis'])}" if plan["apis"] else "") + f": {len(plan['runs'])} runs, "
             + ("cost unknown (nothing measured is stored)" if plan["total_s"] is None
                else f"about {plan['total_s'] / 60:.1f} min")]
    for entry in plan["runs"]:
        minutes = "unknown" if entry["total_s"] is None else f"{entry['total_s'] / 60:.1f} min"
        lines.append(f"  {entry['key']} ({entry['seconds']:g} s): {minutes} "
                     + json.dumps({k: v for k, v in entry["parts_s"].items()}))
    return "\n".join(lines)


def scoped_command(plan: dict) -> str:
    """The cheapest check of ``plan``'s runs: its least costly run, layer L only (the default during an
    optimisation)."""
    from shlex import quote
    eligible = [e for e in plan['runs'] if 'L' in e['admitted_layers']]
    if not eligible:
        return 'No selected material admits L; select an admitted L material separately.'
    known = [e for e in eligible if e["parts_s"].get("L") is not None] or eligible
    entry = min(known, key=lambda e: e["parts_s"].get("L") or 0.0)
    command = (f"python tools/visualizer_replay/native_record_identity.py --mode {plan['mode']} "
               f"--recording {quote(entry['take'])}" + (f" --run {quote(entry['run'])}" if entry["run"] else "")
               + (f" --window {quote(entry['window'])}" if entry.get('window') else "")
               + (f" --role {quote(entry['role'])}" if entry.get('role') else "")
               + f" --seconds {entry['seconds']:g} --store {plan['action']} --layers L --out <evidence folder>")
    cost = entry["parts_s"].get("L")
    return command + ("" if cost is None else f"  (about {cost / 60:.1f} min)")


def guard(mode: str, action: str, runs, layers, apis, store: Path | None = None, full: bool = False,
          milestone_reason: str | None = None) -> dict:
    """The plan of an invocation (``estimate``), refused before anything runs: ``NoJudge`` for a run that cannot
    judge, ``TooCostly`` past ``FULL_LIMIT_S`` or of unknown cost without ``full`` (naming the scoped command)."""
    runs = tuple(runs)
    if "P" in layers:
        refuse_unjudged(mode, action, [material_key(item) if isinstance(item, dict) else run_key(item[0], item[1])
                                      for item in runs if not isinstance(item, dict) or 'P' in item['layers']], apis, store)
    plan = estimate(mode, action, runs, layers, apis, store)
    total = plan["total_s"]
    if total is not None and total > 900 and not (milestone_reason and milestone_reason.strip()):
        raise TooCostly(f"{describe(plan)}\n[BASELINE] refused: over 15 minutes per mode needs --milestone-reason")
    if not full and (total is None or total > FULL_LIMIT_S):
        why = ("its cost is unknown (no measured run is stored)" if total is None
               else f"it is estimated at {total / 60:.1f} min, past {FULL_LIMIT_S / 60:.0f} min")
        raise TooCostly(f"{describe(plan)}\n[BASELINE] refused: {why}; the full set runs once, at the end of an "
                        f"optimisation pass, with --full. The scoped check:\n  {scoped_command(plan)}")
    return plan


def sizes(store: Path | None = None) -> dict[str, int]:
    """Every stored file's size in bytes."""
    folder = Path(store) if store is not None else STORE
    return {file.name: file.stat().st_size for file in sorted(folder.glob("*.json.xz"))}


__all__ = ["CANONICAL", "CANONICAL_DETAIL", "CANONICAL_OVERRIDES", "CODE_VARIANT", "DEFAULT_TIER",
           "DEFERRED_MODES",
           "FIXTURES", "SENTINELS", "Sentinel", "TIERS", "TIER_DECISIONS", "TIER_RUN", "VARIANT_ENUMERATORS",
           "canonical", "fixture", "fixture_identity", "material", "material_problems", "tier",
           "tier_problems", "uncovered_variants", "DIGEST_BYTES", "FLOOR_MARGIN", "FULL_LIMIT_S", "L_COLUMNS", "NoJudge", "P_APIS", "Refused",
           "SIDES", "STORE", "StaleStore", "TooCostly", "check", "column_names", "compare_l", "compare_p", "describe",
           "digest", "estimate", "guard", "load", "module_identity", "path", "refuse_unjudged", "run_key", "save",
           "scoped_command", "short", "sizes", "split", "store_run", "vacuous", "variant_label"]
