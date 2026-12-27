"""Waveform Ribbon's native member names (N5.4): the one rule naming each pass file's block member and the record or
settings field that fills it. The shader files (``rendering.gl_programs.waveform_shader_files``), the generated members
table and the native schema (``waveform_native_schema``) all read it; it imports nothing of theirs."""
from __future__ import annotations

import re
from functools import lru_cache

#: The Bead's look (``waveform_beads.py``), its members the sparks have no use for.
_BEAD_LOOK = frozenset({"uBeadLook", "uBeadColour", "uBeadGlowColour"})
#: The smoke's own members (``waveform_smoke.py``), beside the sparks' cameras.
_SMOKE_LOOK = frozenset({"uSmokeFrame", "uSmokeLook", "uSmokeColour"})

#: A pass whose members hold another pass's values names them as that pass does (one record field fills both): pass id
#: -> (the pass it shares, the members it keeps its own). The floor's reduced pre-pass draws the floor's members
#: (``waveform_plan.floor_prepass``) but its viewport and specular mode, the card's (the core's schema holds at most 256
#: fields); the floor cache's pass (8.W) draws them all.
SHARED_MEMBERS = {"floor_prepass": ("floor", frozenset({"uViewport", "uSpecMode"})),
                  "floor_cache": ("floor", frozenset()),
                  "give_reach": ("give_blur", frozenset()),
                  # The pre-pass's own cache draws the pre-pass's.
                  "floor_prepass_cache": ("floor_prepass", frozenset()),
                  # The stones lie on the floor, in its light (N6.7).
                  "stones": ("floor", frozenset({"uStoneTiles"})),
                  # The ribbons' light again, small, for the Bead's glass to bend.
                  "ribbon_behind": ("ribbon", frozenset({"uViewport"})),
                  # The ribbons as the key light sees them (N4.h).
                  "ribbon_shadow": ("ribbon", frozenset({"uShadow", "uShadowLight"})),
                  # The Bead draws in the sparks' frame: the same cameras on the history axis, mist and grade.
                  "beads": ("bursts", _BEAD_LOOK | {"uEye", "uBackdrop"}),
                  "bead_glow": ("beads", frozenset()),
                  "bead_glow_mirror": ("bursts_mirror", _BEAD_LOOK | {"uEye"}),
                  # The smoke (N6.3) leaves the cloth the field reads and is drawn in the sparks' frame.
                  "smoke_source": ("field", frozenset({"uSmokeWhirls", "uSmokeAmounts", "uSmokeWicks", "uSmokeCloth"})),
                  "smoke": ("bursts", _SMOKE_LOOK | {"uEye"}),
                  "smoke_mirror": ("bursts_mirror", _SMOKE_LOOK | {"uEye"})}

#: One member that holds another pass's value: (pass id, member) -> (that pass, its member). The Bead's glass
#: fades into the floor's backdrop; its mirrored halo has the look of the halo it mirrors.
MEMBER_SOURCES = {("beads", "uBackdrop"): ("floor", "uBackdrop"),
                  # One light's view: the map is drawn and read with it.
                  ("ribbon_shadow", "uShadowLight"): ("floor", "uShadowLight"),
                  # One key light on the floor and on the ribbons' cloth.
                  ("ribbon", "uKey"): ("floor", "uKey"), ("ribbon_mirror", "uKey"): ("floor", "uKey"),
                  ("ribbon_mirror", "uKeyWay"): ("ribbon", "uKeyWay"),
                  # One air for the whirls' two readers, one look for the smoke and its mirror image.
                  ("smoke_source", "uSmokeWhirls"): ("smoke_carry", "uSmokeWhirls"),
                  **{("smoke_mirror", member): ("smoke", member) for member in _SMOKE_LOOK},
                  **{("bead_glow_mirror", member): ("beads", member) for member in _BEAD_LOOK}}

#: The members the core fills itself under their own names (``mode_program.cpp``'s table), never the record or the
#: settings: ``u_srpss_compute``, a compute entry's step counts, and ``u_target_px``, the drawn target's pixels (``conventions.SRPSS_TARGET_CLIP_GLSL``). The Python renderer
#: leaves them zero; the programs read them only on the core's targets (the conventions block's z).
CORE_MEMBERS = frozenset({"u_target_px", "u_srpss_compute"})


@lru_cache(maxsize=None)                                     # a few hundred names, asked for with every picture
def member_name(pass_id: str, member: str) -> str:
    """A pass file's block member name, the record or settings field that fills it: ``<pass>_<member>`` in the core's
    field-name form, lower case words joined by ``_`` (``member_name("ribbon", "uMvp")`` -> ``ribbon_u_mvp``), or that
    of the pass it takes it from (``MEMBER_SOURCES``, ``SHARED_MEMBERS``, followed to their end); a core member keeps
    its own name (``CORE_MEMBERS``)."""
    if member in CORE_MEMBERS:
        return member
    while True:
        shared = SHARED_MEMBERS.get(pass_id)
        if (pass_id, member) in MEMBER_SOURCES:
            pass_id, member = MEMBER_SOURCES[pass_id, member]
        elif shared is not None and member not in shared[1]:
            pass_id = shared[0]
        else:
            break
    return f"{pass_id}_{re.sub(r'(?<!^)(?=[A-Z])', '_', member).lower()}"


__all__ = ["CORE_MEMBERS", "MEMBER_SOURCES", "SHARED_MEMBERS", "member_name"]
