"""The image underlay's program and the packing of mesh vertices, shared by the mesh transitions."""
from __future__ import annotations

from array import array

from rendering.gl_programs.scene3d import SCENE3D_PASS_BLOCK_BINDING, Scene3DBlockLayout
from rendering.quick.scene3d.frame import item_quad_vertex_source


# The image underlay's values (binding plan: uImage 0, the block SCENE3D_PASS_BLOCK_BINDING).
UNDERLAY_BLOCK = Scene3DBlockLayout.of("SceneUnderlay", (("uMatrix", "mat4"), ("uItemSize", "vec2")))
_UNDERLAY_VERTEX = item_quad_vertex_source(UNDERLAY_BLOCK.glsl(SCENE3D_PASS_BLOCK_BINDING))

_IMAGE_FRAGMENT = """#version 460 core
layout(location = 0) in vec2 vUv;
layout(location = 0) out vec4 FragColor;
layout(binding = 0) uniform sampler2D uImage;
void main() { FragColor = texture(uImage, vec2(vUv.x, 1.0-vUv.y)); }
"""


def pack_floats(values) -> bytes:
    """Pack floats as C ``float`` bytes, ready for immutable mesh storage.

    Byte-identical to ``(ctypes.c_float * n)(*values)`` at roughly a third of the
    cost (Glass default: 153k floats, 14 ms -> 4 ms on the render thread), and it
    creates no ctypes array type. ctypes caches one type per array length
    forever, so building ``c_float * n`` for a per-run mesh size added one
    permanent type per distinct size (R-99).
    """
    return array("f", values).tobytes()


# (key, vertex, fragment) of the image underlay.
UNDERLAY_PROGRAM = ("underlay", _UNDERLAY_VERTEX, _IMAGE_FRAGMENT)
