"""Quick Slide renderer with one seam-proof cardinal coverage partition."""

from __future__ import annotations


from ..fullscreen_pass import FullscreenPassRenderer, fullscreen_pass_parts
from ..render_contract import QuickTransitionRenderFrame


_DIRECTION_VECTORS = {
    "left": (-1.0, 0.0),
    "right": (1.0, 0.0),
    "up": (0.0, -1.0),
    "down": (0.0, 1.0),
}
_MOTION_STYLE_CODES = {
    "Linear": 0,
    "Elastic": 1,
    "Wobble": 2,
    "Flex": 3,
    "Perspective Push": 4,
}


_SLIDE_FRAGMENT_SOURCE = """#version 460 core
layout(location = 0) in vec2 vUv;
layout(location = 0) out vec4 FragColor;

layout(binding = 0) uniform sampler2D uOldTex;
layout(binding = 1) uniform sampler2D uNewTex;
// The pass block (N1.6): the item quad's values and this program's, one std140 block at the pass-block binding
// (SCENE3D_PASS_BLOCK_BINDING); the quad's vertex stage declares the same block (quick/transitions/fullscreen_pass).
layout(std140, binding = 18) uniform SlidePass {
    mat4 uMatrix;
    vec2 uItemSize;
    float u_progress;
    vec2 u_direction;
    int u_motionStyle;
    vec2 u_target_px;   // the item's own pixels (its target in the native core, which fills it by this name)
};

float settledSegment(float q) {
    return q*q*q*(q*(6.0*q - 15.0) + 10.0);
}
float elasticArrival(float t) {
    // Position, velocity and acceleration agree at every join. The old late
    // spring branch jumped from speed 1 to 10 at .78, producing a sudden kick.
    if (t < 0.78) return 1.018 * settledSegment(t / 0.78);
    if (t < 0.90) return mix(1.018, 0.995, settledSegment((t - 0.78) / 0.12));
    return mix(0.995, 1.0, settledSegment((t - 0.90) / 0.10));
}

// Intersect the view ray for this output pixel with a shallow, tilted source
// card.  This is a projective image mapping, not an affine UV skew: a plane
// nearer the virtual camera expands and a plane farther away contracts.
vec3 rotateRodrigues(vec3 value, vec3 axis, float angle) {
    return value * cos(angle) + cross(axis, value) * sin(angle)
        + axis * dot(axis, value) * (1.0 - cos(angle));
}
vec2 perspectivePushUv(vec2 localUv, vec2 direction, float t) {
    float aspect = uItemSize.x / max(uItemSize.y, 1.0);
    vec2 screen = (localUv - 0.5) * vec2(2.0 * aspect, 2.0);
    vec3 rayOrigin = vec3(0.0, 0.0, 2.4);
    vec3 rayDirection = normalize(vec3(screen, -2.4));
    float envelope = sin(3.141592653589793 * t);
    envelope *= envelope;
    vec2 physicalDirection = normalize(vec2(direction.x * aspect, direction.y));
    vec3 cardCenter = vec3(-physicalDirection * (0.25 * envelope), -0.10 * envelope);
    vec3 axis = abs(direction.x) > 0.5
        ? vec3(0.0, 1.0, 0.0)
        : vec3(1.0, 0.0, 0.0);
    float tilt = 0.32 * envelope * (direction.x + direction.y);
    vec3 normal = rotateRodrigues(vec3(0.0, 0.0, 1.0), axis, tilt);
    float denom = dot(rayDirection, normal);
    float distance = dot(cardCenter - rayOrigin, normal) / denom;
    vec3 hit = rayOrigin + rayDirection * distance;
    vec3 tangent = abs(direction.x) > 0.5
        ? normalize(cross(axis, normal))
        : normalize(cross(normal, axis));
    vec3 relative = hit - cardCenter;
    vec2 card = abs(direction.x) > 0.5
        ? vec2(dot(relative, tangent), dot(relative, axis))
        : vec2(dot(relative, axis), dot(relative, tangent));
    return clamp(card * vec2(0.5 / aspect, 0.5) + 0.5, 0.0, 1.0);
}

void main() {
    // The pixel's own uv (N5.2a): the interpolated vUv differs in its last bits between renderers and backends; the
    // pixel's centre over the target's pixels does not (the coverage partition's normalized pixel centres).
    vec2 pixelUv = (floor(vUv * u_target_px) + 0.5) / u_target_px;
    vec2 uv = vec2(pixelUv.x, 1.0 - pixelUv.y);
    float t = clamp(u_progress, 0.0, 1.0);
    if (t <= 0.0) {
        FragColor = texture(uOldTex, uv);
        return;
    }
    if (t >= 1.0) {
        FragColor = texture(uNewTex, uv);
        return;
    }
    float travel = u_motionStyle == 1 ? elasticArrival(t) : t;
    float orthogonalAxis = abs(u_direction.x) > 0.5 ? uv.y : uv.x;
    if (u_motionStyle == 3) {
        float envelope = sin(3.141592653589793 * t);
        travel += 0.065 * envelope * envelope
            * sin(6.283185307179586 * orthogonalAxis);
    }

    // Both images use the same sample and exactly one owner. During Elastic's
    // arrival overshoot, its full destination surface clamps at the departing
    // edge so an opposite texture strip cannot wrap into view.
    vec2 shiftedUv = uv - u_direction * travel;
    vec2 localUv = travel > 1.0
        ? clamp(uv - u_direction * (travel - 1.0), 0.0, 1.0)
        : fract(shiftedUv);
    if (u_motionStyle == 2) {
        float envelope = sin(3.141592653589793 * t);
        float wobble = 0.012 * envelope * envelope * (
            sin(12.566370614359172 * orthogonalAxis)
            + 0.5 * sin(25.132741228718345 * orthogonalAxis)
        );
        if (abs(u_direction.x) > 0.5) {
            localUv.y = clamp(localUv.y + wobble, 0.0, 1.0);
        } else {
            localUv.x = clamp(localUv.x + wobble, 0.0, 1.0);
        }
    }
    float axis = abs(u_direction.x) > 0.5 ? uv.x : uv.y;
    float signedDirection = u_direction.x + u_direction.y;
    float destinationOwns = travel >= 1.0 ? 1.0 : (signedDirection < 0.0
        ? step(1.0 - travel, axis)
        : 1.0 - step(travel, axis));

    if (u_motionStyle == 4) {
        // The destination remains a full, moving underlay.  The partition
        // remains the sole coverage owner while the outgoing source uses its
        // true plane intersection above.
        localUv = travel > 1.0 ? clamp(shiftedUv, 0.0, 1.0) : fract(shiftedUv);
    }
    // Keep the established styles on their exact shared sample. Perspective
    // Push replaces only the outgoing card's image mapping.
    vec4 oldColor = texture(uOldTex, localUv);
    if (u_motionStyle == 4) {
        oldColor = texture(uOldTex, perspectivePushUv(localUv, u_direction, t));
    }
    vec4 newColor = texture(uNewTex, localUv);
    FragColor = mix(oldColor, newColor, destinationOwns);
}
"""


def _slide_motion_style(style: object) -> str:
    value = "Linear" if style is None else str(style).strip()
    if value not in _MOTION_STYLE_CODES:
        raise ValueError(f"unknown canonical Slide motion style: {style!r}")
    return value


def _slide_direction_vector(direction: object) -> tuple[float, float]:
    """Resolve one of Slide's four product-supported cardinal directions."""

    value = "left" if direction is None else str(direction).strip().lower()
    vector = _DIRECTION_VECTORS.get(value)
    if vector is None:
        raise ValueError(f"unknown canonical Slide direction: {direction!r}")
    return vector


class QuickSlideRenderer(FullscreenPassRenderer):
    transition_id = "slide"
    label = "Quick Slide"
    fragment_source = _SLIDE_FRAGMENT_SOURCE
    vertex_source, block = fullscreen_pass_parts(fragment_source, "SlidePass")
    value_names = ("u_direction", "u_motionStyle", "u_target_px")

    def resolve(self, frame: QuickTransitionRenderFrame) -> tuple[tuple[float, float], int]:
        direction = _slide_direction_vector(frame.run.request.direction)
        motion_style = _slide_motion_style(frame.run.request.parameter_dict()["motion_style"])
        return direction, _MOTION_STYLE_CODES[motion_style]

    def values(self, resolved, frame: QuickTransitionRenderFrame) -> dict[str, object]:
        direction, style = resolved
        return {"u_direction": direction, "u_motionStyle": style,
                "u_target_px": frame.item_pixels}


def create_transition_renderer() -> QuickSlideRenderer:
    return QuickSlideRenderer()
