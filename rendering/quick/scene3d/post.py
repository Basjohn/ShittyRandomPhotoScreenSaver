"""The full-screen vertex stage the scene passes that cover a whole target share."""
from __future__ import annotations

from rendering.gl_programs.conventions import SRPSS_VERTEX_INDEX_GLSL


# A fragment drawn with it reads ``layout(location = 0) in vec2 vUv``.
FULLSCREEN_VERTEX_SOURCE = "#version 460 core\n" + SRPSS_VERTEX_INDEX_GLSL + """
layout(location = 0) out vec2 vUv;
void main() {
    vec2 corner = vec2((srpssVertexIndex << 1) & 2, srpssVertexIndex & 2);
    vUv = corner;
    gl_Position = vec4(corner * 2.0 - 1.0, 0.0, 1.0);
}
"""
