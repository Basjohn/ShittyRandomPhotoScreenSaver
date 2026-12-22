"""Concrete Rain's native packs (``Docs/Tasks/Design/Concrete_Rain.md``): the program's own texts
(``rendering.native.concrete_rain_program.texts``), every anonymous block given an instance name as every other mode's
packs have one (``extruded_bubble_shaders.instance_name``). Baked by ``tools/concrete_rain_native_shaders.py`` into
``widgets/spotify_visualizer/shaders/concrete_rain``; the program names them (``PACKS``)."""
from __future__ import annotations

import re

from core.settings.concrete_rain_streets import NAMES

PACK_FOLDER = ("widgets", "spotify_visualizer", "shaders", "concrete_rain")


def named_blocks(text: str) -> str:
    """``text`` with an instance name on every anonymous block and its members read through it."""
    from rendering.native.extruded_bubble_shaders import _ANONYMOUS_BLOCK, _BLOCK_MEMBER, instance_name

    def named(match: re.Match) -> str:
        head, block, body = match.groups()
        instance = instance_name(block)
        reads = "\n".join(f"#define {member} {instance}.{member}" for member in _BLOCK_MEMBER.findall(body))
        return f"{head}{body}}} {instance};\n{reads}\n"

    return _ANONYMOUS_BLOCK.sub(named, text)


def source_name(pack: str, street: str = NAMES[0]) -> str:
    """A pack's source file by the program's name for it (``near.comp`` -> ``concrete_rain_near.comp``, the alley's
    ``concrete_rain_alley_near.comp``)."""
    from rendering.native.concrete_rain_program import SHARED

    return f"concrete_rain_{pack}" if street == NAMES[0] or pack in SHARED else f"concrete_rain_{street.lower()}_{pack}"


def shader_files() -> dict[str, str]:
    """Every pack's source file name -> its text, every street's."""
    from rendering.native.concrete_rain_program import texts

    return {source_name(pack, street): named_blocks(text) for street in NAMES for pack, text in texts(street).items()}


def packs(street: str) -> dict[str, bytes]:
    """The baked packs of ``street`` by the program's names, as ``concrete_rain_program.program`` takes them."""
    from rendering.native.concrete_rain_program import pack_names
    from rendering.native.shader_packs import folder_pack

    return {pack: folder_pack(PACK_FOLDER, source_name(pack, street), "run tools/concrete_rain_native_shaders.py --write")
            for pack in pack_names(street)}


__all__ = ["PACK_FOLDER", "named_blocks", "packs", "shader_files", "source_name"]
