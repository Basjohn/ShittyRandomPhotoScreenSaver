"""The scene defocus pass's GLSL library and its tap count (moved from ``rendering.quick.scene3d.defocus`` 8 Dec,
step 6): GL-free, so the native programs and Extruded Bubble's values never load PyOpenGL (that module's
``DefocusLayer`` imports them back)."""
from __future__ import annotations

SCENE_DEFOCUS_GLSL = """
layout(location=0) out vec4 DefocusColour;
layout(location=1) out vec4 DefocusCircle;
void sceneDefocusWrite(vec3 premultiplied, float alpha, float cocPixels) {
    DefocusColour = vec4(premultiplied, alpha);
    DefocusCircle = vec4(cocPixels * alpha, alpha, 0.0, 1.0);
}
"""


DEFOCUS_TAPS = 64


__all__ = ['DEFOCUS_TAPS', 'SCENE_DEFOCUS_GLSL']
