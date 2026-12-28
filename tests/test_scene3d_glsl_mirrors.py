"""The shared 3D library's GLSL functions agree with their CPU mirrors on the GPU.

Tests elsewhere reason about effects through the mirrors (departure, timing,
projection, shadows); this keeps the two from drifting as the library grows.
Each function runs for a table of inputs in an offscreen float target (no window)
and is compared with its mirror. Test-only: production never imports this.
"""
from __future__ import annotations

from dataclasses import dataclass
import dataclasses
import math
import random

import numpy as np
import pytest

from rendering.gl_programs import scene3d as lib
from tests._scene3d_maths import scene3d_random
from tools.gl_reference.gl_resources import delete_program
from rendering.gl_programs.scene3d import (
    SCENE3D_CAMERA, SCENE3D_FAR, SCENE3D_KEY_LIGHT, SCENE3D_NEAR, Vec3,
)


def _dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _normalize(a: Vec3) -> Vec3:
    length = math.sqrt(_dot(a, a))
    return (a[0] / length, a[1] / length, a[2] / length)


def _smoothstep(edge0: float, edge1: float, value: float) -> float:
    t = max(0.0, min(1.0, (value - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def _mix(a: Vec3, b: Vec3, t: float) -> Vec3:
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def _apply(matrix: tuple[float, ...], vector: tuple[float, float, float, float]) -> list[float]:
    # Column-major 4x4, as Qt/OpenGL uniforms.
    return [sum(matrix[column * 4 + row] * vector[column] for column in range(4)) for row in range(4)]


def scene3d_reflection_uv(ray: Vec3) -> tuple[float, float]:
    """CPU mirror of ``sceneReflectionUv``."""
    return 0.5 + ray[0] * 0.5, 0.5 - ray[1] * 0.5


def scene3d_velocity(clip_now: tuple[float, float, float, float], clip_previous: tuple[float, float, float, float],
                     viewport_pixels: tuple[float, float]) -> tuple[float, float]:
    if clip_now[3] <= 0.0 or clip_previous[3] <= 0.0:
        return 0.0, 0.0
    return tuple((clip_now[i] / clip_now[3] - clip_previous[i] / clip_previous[3]) * 0.5 * viewport_pixels[i]
                 for i in range(2))


def scene3d_screen_uv(world: tuple[float, float, float], aspect: float) -> tuple[float, float]:
    """CPU mirror of ``sceneProject`` after the perspective divide, as item UV."""
    x, y, z = world
    scale = SCENE3D_CAMERA / (SCENE3D_CAMERA - z)
    return x / aspect * scale + 0.5, -y * scale + 0.5


def scene3d_impulse(t: float, drag: float, drift: float) -> float:
    """CPU mirror of ``sceneImpulse``."""
    return 1.0 - math.exp(-drag * t) + drift * drag * t


def scene3d_departure_travel(
    start: tuple[float, float],
    heading: tuple[float, float],
    half_box: tuple[float, float],
) -> float:
    """CPU mirror of ``sceneDepartureTravel``."""
    enter, leave = -1e20, 1e20
    for axis in range(2):
        if abs(heading[axis]) < 1e-6:
            if abs(start[axis]) >= half_box[axis]:
                return 0.0
            continue
        a = (-half_box[axis] - start[axis]) / heading[axis]
        b = (half_box[axis] - start[axis]) / heading[axis]
        enter = max(enter, min(a, b))
        leave = min(leave, max(a, b))
    return max(leave, 0.0) if enter < leave else 0.0


def scene3d_cast_on_plane(world: tuple[float, float, float], plane_z: float) -> tuple[float, float]:
    """CPU mirror of ``sceneCastOnPlane``."""
    lift = max(world[2] - plane_z, 0.0)
    return (world[0] - SCENE3D_KEY_LIGHT[0] / SCENE3D_KEY_LIGHT[2] * lift,
            world[1] - SCENE3D_KEY_LIGHT[1] / SCENE3D_KEY_LIGHT[2] * lift)


def scene3d_rotate(point: Vec3, axis: Vec3, angle: float) -> Vec3:
    """CPU mirror of ``sceneRotate`` (axis must be unit length)."""
    c, s = math.cos(angle), math.sin(angle)
    across, along = _cross(axis, point), _dot(axis, point) * (1.0 - c)
    return tuple(p * c + x * s + a * along for p, x, a in zip(point, across, axis))


def scene3d_clip_depth(w: float) -> float:
    """CPU mirror of ``sceneClipDepth``: clip z for a point w in front of the camera."""
    return ((SCENE3D_FAR + SCENE3D_NEAR) * w - 2.0 * SCENE3D_FAR * SCENE3D_NEAR) / (SCENE3D_FAR - SCENE3D_NEAR)


def scene3d_shade(albedo: Vec3, normal: Vec3, world: Vec3, ambient: float, specular: float,
                  shininess: float, rim: float) -> Vec3:
    """CPU mirror of ``sceneShade``."""
    view = _normalize((-world[0], -world[1], SCENE3D_CAMERA - world[2]))
    diffuse = max(_dot(normal, SCENE3D_KEY_LIGHT), 0.0)
    halfway = _normalize(tuple(k + v for k, v in zip(SCENE3D_KEY_LIGHT, view)))
    highlight = max(_dot(normal, halfway), 0.0) ** shininess
    fresnel = (1.0 - max(_dot(normal, view), 0.0)) ** 5.0
    extra = specular * highlight + rim * fresnel
    return tuple(a * (ambient + (1.0 - ambient) * diffuse) + extra for a in albedo)


@dataclass(frozen=True, slots=True)
class Scene3DMaterial:
    """CPU mirror of ``SceneMaterial``."""

    albedo: Vec3
    roughness: float
    metalness: float
    specular: float = 0.5
    emissive: Vec3 = (0.0, 0.0, 0.0)


@dataclass(frozen=True, slots=True)
class Scene3DLight:
    """CPU mirror of ``SceneLight`` (kind 0 directional, 1 point, 2 spot)."""

    kind: int
    vector: Vec3
    colour: Vec3
    range: float = 1.0
    axis: Vec3 = (0.0, 0.0, -1.0)
    cos_inner: float = 1.0
    cos_outer: float = 0.0


def scene3d_material_f0(material: Scene3DMaterial) -> Vec3:
    """CPU mirror of ``sceneMaterialF0``."""
    return _mix((0.08 * material.specular,) * 3, material.albedo, material.metalness)


def _material_roughness(material: Scene3DMaterial) -> float:
    return max(0.045, min(1.0, material.roughness))


def scene3d_ggx(nh: float, roughness: float) -> float:
    """CPU mirror of ``sceneGgx``."""
    a2 = roughness ** 4
    d = nh * nh * (a2 - 1.0) + 1.0
    return a2 / (math.pi * d * d)


def scene3d_smith(nv: float, nl: float, roughness: float) -> float:
    """CPU mirror of ``sceneSmith``."""
    k = (roughness + 1.0) ** 2 / 8.0
    return nv / (nv * (1.0 - k) + k) * nl / (nl * (1.0 - k) + k)


def scene3d_schlick(f0: Vec3, cosine: float) -> Vec3:
    """CPU mirror of ``sceneSchlick``."""
    weight = (1.0 - max(0.0, min(1.0, cosine))) ** 5
    return tuple(f + (1.0 - f) * weight for f in f0)


def scene3d_brdf_light(material: Scene3DMaterial, n: Vec3, v: Vec3, l: Vec3, radiance: Vec3) -> Vec3:
    """CPU mirror of ``sceneBrdfLight``."""
    nl = _dot(n, l)
    if nl <= 0.0:
        return (0.0, 0.0, 0.0)
    nv = max(_dot(n, v), 1e-4)
    h = _normalize(tuple(a + b for a, b in zip(l, v)))
    roughness = _material_roughness(material)
    fresnel = scene3d_schlick(scene3d_material_f0(material), _dot(v, h))
    lobe = scene3d_ggx(max(_dot(n, h), 0.0), roughness) * scene3d_smith(nv, nl, roughness) / (4.0 * nv * nl)
    return tuple((((1.0 - f) * (1.0 - material.metalness) * a / math.pi) + f * lobe) * r * nl
                 for f, a, r in zip(fresnel, material.albedo, radiance))


def scene3d_light_at(light: Scene3DLight, world: Vec3) -> tuple[Vec3, Vec3]:
    """CPU mirror of ``sceneLightAt``: (direction toward the light, radiance)."""
    if light.kind == 0:
        return _normalize(light.vector), light.colour
    to_light = tuple(a - b for a, b in zip(light.vector, world))
    distance2 = max(_dot(to_light, to_light), 1e-8)
    direction = tuple(value / math.sqrt(distance2) for value in to_light)
    ratio = distance2 / (light.range * light.range)
    window = max(0.0, min(1.0, 1.0 - ratio * ratio))
    strength = window * window / max(distance2, 1e-4)
    if light.kind == 2:
        strength *= _smoothstep(light.cos_outer, light.cos_inner,
                                _dot(tuple(-value for value in direction), _normalize(light.axis)))
    return direction, tuple(c * strength for c in light.colour)


def _camera_view(world: Vec3) -> Vec3:
    return _normalize((-world[0], -world[1], SCENE3D_CAMERA - world[2]))


def scene3d_material_lit(material: Scene3DMaterial, n: Vec3, world: Vec3, key: Vec3, ambient: Vec3) -> Vec3:
    """CPU mirror of ``sceneMaterialLit``."""
    lit = scene3d_brdf_light(material, n, _camera_view(world), SCENE3D_KEY_LIGHT, key)
    return tuple(value + am * a * (1.0 - material.metalness) + e
                 for value, am, a, e in zip(lit, ambient, material.albedo, material.emissive))


def scene3d_environment_brdf(f0: Vec3, roughness: float, nv: float) -> Vec3:
    """CPU mirror of ``sceneEnvironmentBrdf``."""
    r = [roughness * c0 + c1 for c0, c1 in zip((-1.0, -0.0275, -0.572, 0.022), (1.0, 0.0425, 1.04, -0.04))]
    a004 = min(r[0] * r[0], 2.0 ** (-9.28 * nv)) * r[0] + r[1]
    scale, bias = -1.04 * a004 + r[2], 1.04 * a004 + r[3]
    return tuple(f * scale + bias for f in f0)


def scene3d_point_light(normal: Vec3, world: Vec3, light: Vec3, colour: Vec3, falloff: float) -> Vec3:
    """CPU mirror of ``scenePointLight``."""
    to_light = tuple(l - w for l, w in zip(light, world))
    distance2 = _dot(to_light, to_light)
    inverse = 1.0 / math.sqrt(max(distance2, 1e-6))
    facing = max(_dot(normal, tuple(v * inverse for v in to_light)), 0.0)
    return tuple(c * facing / (1.0 + distance2 * falloff) for c in colour)


def scene3d_ember(t: float) -> Vec3:
    """CPU mirror of ``sceneEmber``."""
    t = max(0.0, min(1.0, t))
    warm = _mix((0.50, 0.05, 0.01), (1.0, 0.42, 0.08), _smoothstep(0.0, 0.55, t))
    return _mix(warm, (1.0, 0.90, 0.62), _smoothstep(0.55, 1.0, t))


def scene3d_soft_rect(local: tuple[float, float], feather: float) -> float:
    """CPU mirror of ``sceneSoftRect``."""
    return ((1.0 - _smoothstep(0.5 - feather, 0.5 + feather, abs(local[0])))
            * (1.0 - _smoothstep(0.5 - feather, 0.5 + feather, abs(local[1]))))


@dataclass(frozen=True)
class Scene3DPiece:
    """CPU mirror of ``ScenePiece``."""

    centre: Vec3
    extent: Vec3
    tilt_axis: Vec3
    tilt: float
    spin_axis: Vec3
    spin: float


def scene3d_piece_point(piece: Scene3DPiece, unit: Vec3) -> Vec3:
    """CPU mirror of ``scenePiecePoint``."""
    local = tuple(u * e for u, e in zip(unit, piece.extent))
    turned = scene3d_rotate(scene3d_rotate(local, piece.tilt_axis, piece.tilt), piece.spin_axis, piece.spin)
    return tuple(c + t for c, t in zip(piece.centre, turned))


def scene3d_piece_shadow(matrix: tuple[float, ...], item_size: tuple[float, float], piece: Scene3DPiece,
                         plane: float, corner: tuple[float, float]) -> dict[str, object]:
    """CPU mirror of ``scenePieceShadow``: clip, screen, local, feather, on_screen, low."""
    aspect = item_size[0] / item_size[1]
    extent = min(abs(piece.extent[0]), abs(piece.extent[1]))
    height = max(piece.centre[2] - plane, 0.0)
    thick = 1.0 + abs(piece.extent[2]) / extent
    feather = 0.04 + 0.15 * height / extent
    grown = tuple((c - 0.5) * (thick + 2.0 * feather) for c in corner)
    cast = scene3d_cast_on_plane(scene3d_piece_point(piece, (grown[0], grown[1], 0.5)), plane)
    screen = (cast[0] / aspect + 0.5, -cast[1] + 0.5)
    depth = max(SCENE3D_CAMERA - piece.centre[2], SCENE3D_NEAR)
    seen = (piece.centre[0] * SCENE3D_CAMERA / depth / aspect + 0.5, -piece.centre[1] * SCENE3D_CAMERA / depth + 0.5)
    outside = (max(-seen[0], seen[0] - 1.0, 0.0) * aspect, max(-seen[1], seen[1] - 1.0, 0.0))
    return {
        "clip": tuple(_apply(matrix, (screen[0] * item_size[0], screen[1] * item_size[1], 0.0, 1.0))),
        "screen": screen, "local": (grown[0] / thick, grown[1] / thick), "feather": feather / thick,
        "on_screen": 1.0 - _smoothstep(0.0, 0.12, max(outside)), "low": 1.0 - _smoothstep(0.04, 0.5, height),
    }


def scene3d_streak(matrix: tuple[float, ...], item_size: tuple[float, float], tail: Vec3, head: Vec3,
                   width: float, corner: tuple[float, float]) -> tuple[float, float, float, float]:
    """CPU mirror of ``sceneStreak``: clip position of one streak corner."""
    aspect = item_size[0] / item_size[1]
    wt, wh = SCENE3D_CAMERA - tail[2], SCENE3D_CAMERA - head[2]
    if min(wt, wh) <= SCENE3D_NEAR:
        return (2.0, 2.0, 2.0, 1.0)
    a = ((tail[0] / aspect * SCENE3D_CAMERA / wt + 0.5) * item_size[0], (-tail[1] * SCENE3D_CAMERA / wt + 0.5) * item_size[1])
    b = ((head[0] / aspect * SCENE3D_CAMERA / wh + 0.5) * item_size[0], (-head[1] * SCENE3D_CAMERA / wh + 0.5) * item_size[1])
    axis = (b[0] - a[0], b[1] - a[1])
    span = math.hypot(*axis)
    along = (axis[0] / span, axis[1] / span) if span > 1e-3 else (1.0, 0.0)
    size = width * SCENE3D_CAMERA / wh
    start = (a[0] - along[0] * size * 0.5, a[1] - along[1] * size * 0.5)
    end = (b[0] + along[0] * size * 0.5, b[1] + along[1] * size * 0.5)
    point = (start[0] + (end[0] - start[0]) * corner[0] - along[1] * (corner[1] - 0.5) * size,
             start[1] + (end[1] - start[1]) * corner[0] + along[0] * (corner[1] - 0.5) * size)
    clip = _apply(matrix, (point[0], point[1], 0.0, 1.0))
    w = wt + (wh - wt) * corner[0]
    clip[2] = scene3d_clip_depth(w) / w * clip[3]
    return tuple(clip)


def scene3d_particle_at(origin: Vec3, velocity: Vec3, drag: float, fall: float, t: float) -> Vec3:
    """CPU mirror of ``sceneParticleAt``."""
    reach = (1.0 - math.exp(-drag * t)) / drag
    return (origin[0] + velocity[0] * reach, origin[1] + velocity[1] * reach - fall * t * t,
            origin[2] + velocity[2] * reach)


def scene3d_particle_streak(matrix: tuple[float, ...], item_size: tuple[float, float], origin: Vec3, velocity: Vec3,
                            drag: float, fall: float, t: float, trail: float, width: float,
                            corner: tuple[float, float]) -> tuple[float, float, float, float]:
    """CPU mirror of ``sceneParticleStreak``."""
    head = scene3d_particle_at(origin, velocity, drag, fall, t)
    tail = scene3d_particle_at(origin, velocity, drag, fall, max(t - trail, 0.0))
    return scene3d_streak(matrix, item_size, tail, head, width, corner)


def scene3d_screen_uv_at(world: Vec3, aspect: float, distance: float) -> tuple[float, float]:
    """CPU mirror of ``sceneProjectAt`` after the divide, as item UV."""
    scale = distance / (distance - world[2])
    return world[0] / aspect * scale + 0.5, -world[1] * scale + 0.5


pytestmark = pytest.mark.qt

_ITEM = (1600.0, 900.0)
# Item pixels -> clip space, as Qt Quick hands a full-window item.
_MATRIX = (2 / _ITEM[0], 0, 0, 0, 0, -2 / _ITEM[1], 0, 0, 0, 0, 1, 0, -1, 1, 0, 1)
_MATRIX_GLSL = "mat4(" + ", ".join(f"{value:.9f}" for value in _MATRIX) + ")"


class _GlslProbe:
    """Evaluate a GLSL body per input column into an RGBA32F row and read it back."""

    _VERTEX = """#version 460 core
void main() { vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0); }
"""

    def __init__(self) -> None:
        from OpenGL import GL as gl
        from PySide6.QtGui import QGuiApplication, QOffscreenSurface, QOpenGLContext, QSurfaceFormat

        self.gl = gl
        self.app = QGuiApplication.instance() or QGuiApplication([])
        fmt = QSurfaceFormat()
        fmt.setRenderableType(QSurfaceFormat.OpenGL)
        fmt.setProfile(QSurfaceFormat.CoreProfile)
        fmt.setVersion(4, 6)
        self.context = QOpenGLContext()
        self.context.setFormat(fmt)
        assert self.context.create()
        self.surface = QOffscreenSurface()
        self.surface.setFormat(self.context.format())
        self.surface.create()
        assert self.context.makeCurrent(self.surface)
        self.vao = int(gl.glGenVertexArrays(1))
        self.programs: dict[str, int] = {}
        self.names: list[tuple[str, int]] = []

    def run(self, body: str, samples: list[list[tuple[float, ...]]], declarations: str = "") -> np.ndarray:
        from tools.gl_reference.gl_resources import compile_program

        gl = self.gl
        count, rows = len(samples), len(samples[0])
        key = declarations + body
        if key not in self.programs:
            fragment = ("#version 460 core\nout vec4 FragColor;\nuniform sampler2D uArgs;\n" + lib.SCENE3D_GLSL + declarations
                        + "vec4 arg(int row) { return texelFetch(uArgs, ivec2(int(gl_FragCoord.x), row), 0); }\n"
                        + f"const mat4 MATRIX = {_MATRIX_GLSL};\nconst vec2 ITEM = vec2({_ITEM[0]:.1f}, {_ITEM[1]:.1f});\n"
                        + "void main() {\n" + body + "\n}\n")
            self.programs[key] = compile_program(self._VERTEX, fragment, label="scene3d mirror probe")
        data = np.zeros((rows, count, 4), dtype=np.float32)
        for column, sample in enumerate(samples):
            for row, values in enumerate(sample):
                data[row, column, : len(values)] = values
        args, target, fbo = int(gl.glGenTextures(1)), int(gl.glGenTextures(1)), int(gl.glGenFramebuffers(1))
        try:
            gl.glBindTexture(gl.GL_TEXTURE_2D, args)
            gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_RGBA32F, count, rows, 0, gl.GL_RGBA, gl.GL_FLOAT, data)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MIN_FILTER, gl.GL_NEAREST)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MAG_FILTER, gl.GL_NEAREST)
            gl.glBindTexture(gl.GL_TEXTURE_2D, target)
            gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_RGBA32F, count, 1, 0, gl.GL_RGBA, gl.GL_FLOAT, None)
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, fbo)
            gl.glFramebufferTexture2D(gl.GL_FRAMEBUFFER, gl.GL_COLOR_ATTACHMENT0, gl.GL_TEXTURE_2D, target, 0)
            assert gl.glCheckFramebufferStatus(gl.GL_FRAMEBUFFER) == gl.GL_FRAMEBUFFER_COMPLETE
            gl.glViewport(0, 0, count, 1)
            gl.glUseProgram(self.programs[key])
            gl.glActiveTexture(gl.GL_TEXTURE0)
            gl.glBindTexture(gl.GL_TEXTURE_2D, args)
            gl.glUniform1i(gl.glGetUniformLocation(self.programs[key], "uArgs"), 0)
            gl.glBindVertexArray(self.vao)
            gl.glDrawArrays(gl.GL_TRIANGLES, 0, 3)
            pixels = gl.glReadPixels(0, 0, count, 1, gl.GL_RGBA, gl.GL_FLOAT)
            return np.asarray(pixels, dtype=np.float64).reshape(count, 4)
        finally:
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, 0)
            gl.glDeleteFramebuffers(1, [fbo])
            gl.glDeleteTextures([args, target])

    def close(self) -> None:
        gl = self.gl
        for program in self.programs.values():
            delete_program(program)
        gl.glDeleteVertexArrays(1, [self.vao])
        self.context.doneCurrent()


@pytest.fixture(scope="module")
def probe(qt_app):
    result = _GlslProbe()
    yield result
    result.close()


def _check(gpu: np.ndarray, cpu: list, *, tolerance: float = 2e-4) -> None:
    expected = np.asarray([list(value) if isinstance(value, tuple) else [value] for value in cpu], dtype=np.float64)
    actual = gpu[:, : expected.shape[1]]
    scale = np.maximum(1.0, np.abs(expected))
    worst = float(np.max(np.abs(actual - expected) / scale))
    assert worst <= tolerance, f"GPU and CPU mirror differ by {worst:.2e} (relative)"


def _unit(rng: random.Random) -> tuple[float, float, float]:
    return _normalize((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)))


def test_impulse_and_departure_match(probe):
    rng = random.Random(1)
    impulse = [(rng.uniform(0, 1.2), rng.uniform(1, 30), rng.uniform(0, 0.5)) for _ in range(128)]
    gpu = probe.run("vec4 a = arg(0); FragColor = vec4(sceneImpulse(a.x, a.y, a.z));", [[s] for s in impulse])
    _check(gpu, [scene3d_impulse(*s) for s in impulse])

    departures = []
    for _ in range(160):
        angle = rng.uniform(0, 2 * math.pi)
        heading = (math.cos(angle), math.sin(angle))
        if min(abs(heading[0]), abs(heading[1])) < 0.05:
            continue
        departures.append(((rng.uniform(-2, 2), rng.uniform(-1.5, 1.5)), heading, (rng.uniform(0.6, 1.2), rng.uniform(0.4, 0.7))))
    departures += [((0.2, 0.1), (1.0, 0.0), (0.9, 0.5)), ((0.2, 0.9), (1.0, 0.0), (0.9, 0.5)), ((0.0, 0.0), (0.0, -1.0), (0.9, 0.5))]
    gpu = probe.run("vec4 a = arg(0), b = arg(1); FragColor = vec4(sceneDepartureTravel(a.xy, a.zw, b.xy));",
                    [[(*start, *heading), half] for start, heading, half in departures])
    _check(gpu, [scene3d_departure_travel(*d) for d in departures], tolerance=1e-3)


def test_projection_depth_and_shadow_casting_match(probe):
    rng = random.Random(2)
    worlds = [(rng.uniform(-1, 1), rng.uniform(-0.6, 0.6), rng.uniform(-1.0, 2.5)) for _ in range(128)]
    gpu = probe.run(
        "vec4 clip = sceneProject(MATRIX, ITEM, arg(0).xyz);"
        "vec2 ndc = clip.xy / clip.w;"
        "FragColor = vec4((ndc.x + 1.0) * 0.5, (1.0 - ndc.y) * 0.5, clip.z / clip.w, clip.w);",
        [[w] for w in worlds])
    aspect = _ITEM[0] / _ITEM[1]
    _check(gpu, [(*scene3d_screen_uv(w, aspect), scene3d_clip_depth(lib.SCENE3D_CAMERA - w[2]) /
                  (lib.SCENE3D_CAMERA - w[2]), lib.SCENE3D_CAMERA - w[2]) for w in worlds])

    casts = [((rng.uniform(-1, 1), rng.uniform(-0.5, 0.5), rng.uniform(-0.2, 1.0)), rng.uniform(-0.1, 0.0)) for _ in range(64)]
    gpu = probe.run("vec4 a = arg(0); FragColor = vec4(sceneCastOnPlane(a.xyz, a.w), 0.0, 0.0);",
                    [[(*w, plane)] for w, plane in casts])
    _check(gpu, [scene3d_cast_on_plane(w, plane) for w, plane in casts])


def test_pieces_and_their_shadows_match(probe):
    rng = random.Random(9)
    pieces = []
    for _ in range(96):
        piece = Scene3DPiece(
            (rng.uniform(-1.2, 1.2), rng.uniform(-0.7, 0.7), rng.uniform(-0.05, 0.8)),
            (rng.uniform(0.02, 0.1), -rng.uniform(0.02, 0.1), rng.uniform(0.0, 0.05)),
            _unit(rng), rng.uniform(-1, 1), _unit(rng), rng.uniform(-6, 6))
        pieces.append((piece, rng.uniform(-0.05, 0.0), (rng.random(), rng.random()), (rng.uniform(-.5, .5), rng.uniform(-.5, .5))))
    head = ("vec4 c = arg(0), e = arg(1), a = arg(2), b = arg(3), k = arg(4);"
            "ScenePiece piece = ScenePiece(c.xyz, e.xyz, a.xyz, a.w, b.xyz, b.w);")
    rows = [[(*piece.centre, plane), piece.extent, (*piece.tilt_axis, piece.tilt), (*piece.spin_axis, piece.spin),
             (*corner, *unit)] for piece, plane, corner, unit in pieces]
    gpu = probe.run(head + "FragColor = vec4(scenePiecePoint(piece, vec3(k.z, k.w, 0.3)), 0.0);", rows)
    _check(gpu, [scene3d_piece_point(piece, (unit[0], unit[1], 0.3)) for piece, _p, _c, unit in pieces])
    shadows = [scene3d_piece_shadow(_MATRIX, _ITEM, piece, plane, corner) for piece, plane, corner, _u in pieces]
    gpu = probe.run(head + "FragColor = scenePieceShadow(MATRIX, ITEM, piece, c.w, k.xy).clip;", rows)
    _check(gpu, [s["clip"] for s in shadows])
    gpu = probe.run(head + "SceneShadow s = scenePieceShadow(MATRIX, ITEM, piece, c.w, k.xy);"
                           "FragColor = vec4(s.screen, s.local);", rows)
    _check(gpu, [(*s["screen"], *s["local"]) for s in shadows])
    gpu = probe.run(head + "SceneShadow s = scenePieceShadow(MATRIX, ITEM, piece, c.w, k.xy);"
                           "FragColor = vec4(s.feather, s.onScreen, s.low, 0.0);", rows)
    _check(gpu, [(s["feather"], s["on_screen"], s["low"]) for s in shadows])


def test_cameras_match_and_rest_exactly(probe):
    rng = random.Random(7)
    aspect = _ITEM[0] / _ITEM[1]
    cases = []
    for _ in range(96):
        world = (rng.uniform(-1, 1), rng.uniform(-0.6, 0.6), rng.uniform(-0.5, 1.5))
        a = (rng.uniform(2.5, 4.0), rng.uniform(1.0, 1.3), rng.uniform(-0.05, 0.05), rng.uniform(-0.05, 0.05))
        b = (rng.uniform(-0.1, 0.1), rng.uniform(-0.1, 0.1), 0.0, 0.0)
        cases.append((world, a, b))
    gpu = probe.run(
        "vec4 clip = sceneProjectCamera(MATRIX, ITEM, arg(0).xyz, arg(1), arg(2));"
        "vec2 ndc = clip.xy / clip.w; FragColor = vec4((ndc.x + 1.0) * 0.5, (1.0 - ndc.y) * 0.5, 0.0, 0.0);",
        [[w, a, b] for w, a, b in cases])
    _check(gpu, [lib.scene3d_camera_uv(w, aspect, a, b) for w, a, b in cases])

    distances = [((rng.uniform(-1, 1), rng.uniform(-0.6, 0.6), rng.uniform(-0.5, 1.5)), rng.uniform(2.5, 4.0)) for _ in range(64)]
    gpu = probe.run(
        "vec4 a = arg(0); vec4 clip = sceneProjectAt(MATRIX, ITEM, a.xyz, a.w);"
        "vec2 ndc = clip.xy / clip.w; FragColor = vec4((ndc.x + 1.0) * 0.5, (1.0 - ndc.y) * 0.5, 0.0, 0.0);",
        [[(*w, d)] for w, d in distances])
    _check(gpu, [scene3d_screen_uv_at(w, aspect, d) for w, d in distances])

    # A camera at rest is exactly the resting projection: same clip coordinates, bit for bit.
    gpu = probe.run(
        "vec4 a = arg(0); FragColor = sceneProjectCamera(MATRIX, ITEM, a.xyz, vec4(a.w, 1.0, 0.0, 0.0), vec4(0.0))"
        " - sceneProjectAt(MATRIX, ITEM, a.xyz, a.w);",
        [[(*w, d)] for w, d in distances])
    assert np.count_nonzero(gpu) == 0


def test_rotation_hash_and_colour_functions_match(probe):
    rng = random.Random(3)
    rotations = [((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)), _unit(rng), rng.uniform(-8, 8)) for _ in range(96)]
    gpu = probe.run("vec4 a = arg(0), b = arg(1); FragColor = vec4(sceneRotate(a.xyz, b.xyz, b.w), 0.0);",
                    [[p, (*axis, angle)] for p, axis, angle in rotations])
    _check(gpu, [scene3d_rotate(*r) for r in rotations])

    keys = [(rng.randrange(0, 1 << 20), rng.randrange(0, 64), rng.randrange(1, 65536)) for _ in range(256)]
    gpu = probe.run("vec4 a = arg(0); FragColor = vec4(sceneRandom(uint(a.x), uint(a.y), uint(a.z)));",
                    [[k] for k in keys])
    _check(gpu, [scene3d_random(*k) for k in keys], tolerance=1e-6)

    embers = [rng.uniform(-0.2, 1.2) for _ in range(64)]
    gpu = probe.run("FragColor = vec4(sceneEmber(arg(0).x), 0.0);", [[(t,)] for t in embers])
    _check(gpu, [scene3d_ember(t) for t in embers])

    rects = [((rng.uniform(-0.8, 0.8), rng.uniform(-0.8, 0.8)), rng.uniform(0.01, 0.3)) for _ in range(64)]
    gpu = probe.run("vec4 a = arg(0); FragColor = vec4(sceneSoftRect(a.xy, a.z));", [[(*local, f)] for local, f in rects])
    _check(gpu, [scene3d_soft_rect(*r) for r in rects])


def test_lighting_matches(probe):
    rng = random.Random(4)
    cases = [((rng.random(), rng.random(), rng.random()), _unit(rng),
              (rng.uniform(-1, 1), rng.uniform(-0.5, 0.5), rng.uniform(-0.2, 1.5)),
              (rng.uniform(0.2, 0.6), rng.uniform(0, 0.5), rng.uniform(8, 40), rng.uniform(0, 0.2))) for _ in range(96)]
    gpu = probe.run(
        "vec4 a = arg(0), n = arg(1), w = arg(2), p = arg(3);"
        "FragColor = vec4(sceneShade(a.xyz, n.xyz, w.xyz, p.x, p.y, p.z, p.w), 0.0);",
        [[albedo, normal, world, params] for albedo, normal, world, params in cases])
    _check(gpu, [scene3d_shade(albedo, normal, world, *params) for albedo, normal, world, params in cases], tolerance=5e-4)

    lights = [(_unit(rng), (rng.uniform(-1, 1), rng.uniform(-0.5, 0.5), rng.uniform(-0.2, 1.0)),
               (rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5), 0.35), (1.0, 0.55, 0.22), rng.uniform(1, 12)) for _ in range(96)]
    gpu = probe.run(
        "vec4 n = arg(0), w = arg(1), l = arg(2), c = arg(3);"
        "FragColor = vec4(scenePointLight(n.xyz, w.xyz, l.xyz, c.xyz, c.w), 0.0);",
        [[normal, world, light, (*colour, falloff)] for normal, world, light, colour, falloff in lights])
    _check(gpu, [scene3d_point_light(*l) for l in lights])


def test_streaks_match(probe):
    rng = random.Random(5)
    streaks = []
    for _ in range(96):
        tail = (rng.uniform(-0.8, 0.8), rng.uniform(-0.4, 0.4), rng.uniform(-0.2, 1.5))
        head = (tail[0] + rng.uniform(-0.1, 0.1), tail[1] + rng.uniform(-0.1, 0.1), tail[2] + rng.uniform(-0.1, 0.1))
        streaks.append((tail, head, rng.uniform(1, 6), (rng.random(), rng.random())))
    gpu = probe.run(
        "vec4 t = arg(0), h = arg(1), c = arg(2);"
        "FragColor = sceneStreak(MATRIX, ITEM, t.xyz, h.xyz, c.z, c.xy);",
        [[tail, head, (*corner, width)] for tail, head, width, corner in streaks])
    _check(gpu, [scene3d_streak(_MATRIX, _ITEM, tail, head, width, corner) for tail, head, width, corner in streaks],
           tolerance=1e-3)


def test_particles_match(probe):
    rng = random.Random(8)
    cases = []
    for _ in range(96):
        origin = (rng.uniform(-0.8, 0.8), rng.uniform(-0.4, 0.4), rng.uniform(0.0, 0.3))
        velocity = (rng.uniform(-4, 4), rng.uniform(-4, 4), rng.uniform(0, 2))
        cases.append((origin, velocity, rng.uniform(2, 20), rng.uniform(0, 3), rng.uniform(0.001, 0.3),
                      rng.uniform(0, 0.01), rng.uniform(1, 6), (rng.random(), rng.random())))
    gpu = probe.run("vec4 o = arg(0), v = arg(1), p = arg(2);"
                    "FragColor = vec4(sceneParticleAt(o.xyz, v.xyz, p.x, p.y, p.z), 0.0);",
                    [[origin, velocity, (drag, fall, t)] for origin, velocity, drag, fall, t, *_ in cases])
    _check(gpu, [scene3d_particle_at(origin, velocity, drag, fall, t)
                 for origin, velocity, drag, fall, t, *_ in cases])
    gpu = probe.run("vec4 o = arg(0), v = arg(1), p = arg(2), c = arg(3);"
                    "FragColor = sceneParticleStreak(MATRIX, ITEM, o.xyz, v.xyz, p.x, p.y, p.z, p.w, c.z, c.xy);",
                    [[origin, velocity, (drag, fall, t, trail), (*corner, width)]
                     for origin, velocity, drag, fall, t, trail, width, corner in cases])
    _check(gpu, [scene3d_particle_streak(_MATRIX, _ITEM, origin, velocity, drag, fall, t, trail, width, corner)
                 for origin, velocity, drag, fall, t, trail, width, corner in cases], tolerance=1e-3)


def test_reflection_uv_matches(probe):
    rng = random.Random(10)
    rays = [_unit(rng) for _ in range(64)]
    gpu = probe.run("FragColor = vec4(sceneReflectionUv(arg(0).xyz), 0.0, 0.0);", [[ray] for ray in rays])
    _check(gpu, [scene3d_reflection_uv(ray) for ray in rays])
    assert scene3d_reflection_uv((0.0, 0.0, 1.0)) == (0.5, 0.5)   # looking straight back: the centre


def test_velocity_matches(probe):
    rng = random.Random(7)
    cases = []
    for _ in range(96):
        now = (rng.uniform(-2, 2), rng.uniform(-2, 2), rng.uniform(-1, 1), rng.uniform(-0.2, 3.0))
        previous = (now[0] + rng.uniform(-0.3, 0.3), now[1] + rng.uniform(-0.3, 0.3), now[2],
                    now[3] + rng.uniform(-0.3, 0.3))
        cases.append((now, previous, (rng.uniform(640, 3840), rng.uniform(360, 2160))))
    gpu = probe.run("vec4 a = arg(0), b = arg(1), c = arg(2); FragColor = vec4(sceneVelocity(a, b, c.xy), 0.0, 0.0);",
                    [[now, previous, viewport] for now, previous, viewport in cases])
    _check(gpu, [scene3d_velocity(now, previous, viewport) for now, previous, viewport in cases])
    # Still, and behind the camera, a point has no motion.
    assert scene3d_velocity((0.3, 0.2, 0.0, 1.5), (0.3, 0.2, 0.0, 1.5), (2560, 1440)) == (0.0, 0.0)
    assert scene3d_velocity((0.3, 0.2, 0.0, -0.1), (0.1, 0.2, 0.0, 1.5), (2560, 1440)) == (0.0, 0.0)


def test_a_drifted_mirror_is_caught(probe):
    # Negative control: a mirror that drifts by a hair from its shader fails the bar.
    rng = random.Random(6)
    impulse = [(rng.uniform(0.05, 1.0), rng.uniform(1, 30), rng.uniform(0, 0.5)) for _ in range(64)]
    gpu = probe.run("vec4 a = arg(0); FragColor = vec4(sceneImpulse(a.x, a.y, a.z));", [[s] for s in impulse])
    with pytest.raises(AssertionError):
        _check(gpu, [scene3d_impulse(t, drag, drift + 0.01) for t, drag, drift in impulse])


def test_the_hash_is_uniform():
    values = [scene3d_random(key, 7, 713) for key in range(20000)]
    counts, _edges = np.histogram(values, bins=20, range=(0.0, 1.0))
    assert counts.min() > 850 and counts.max() < 1150
    assert abs(float(np.mean(values)) - 0.5) < 0.01


def test_motion_transforms_keep_the_shader_and_add_its_motion():
    vertex = """#version 460 core
uniform mat4 uMatrix;
// the run's progress
uniform float uProgress, uDepth;
out vec2 vUv;
void main() {
    float t = uProgress * 2.0;
    if (t <= 0.0) { gl_Position = vec4(2., 2., 2., 1.); return; }
    gl_Position = uMatrix * vec4(t, uDepth, 0.0, 1.0);
    vUv = vec2(uProgress);
}
"""
    moving = lib.scene3d_motion_vertex(vertex)
    assert moving.startswith("#version 460 core\n")
    assert "uniform float uProgress, uDepth;" in moving           # the declaration stays
    assert "float t = sceneTime * 2.0;" in moving and "vUv = vec2(sceneTime);" in moving
    assert "void sceneVertexMain()" in moving and moving.count("void main()") == 1
    assert "sceneTime = uProgressBefore;" in moving and "vClipBefore" in moving
    fragment = "#version 460 core\nin vec2 vUv;\nout vec4 FragColor;\nvoid main() { FragColor = vec4(vUv, 0.0, 1.0); }\n"
    writing = lib.scene3d_motion_fragment(fragment)
    assert "layout(location = 0) out vec4 FragColor;" in writing
    assert "layout(location = 1) out vec4 SceneMotion;" in writing and "vec2 sceneVelocity(" in writing
    assert "void sceneFragmentMain()" in writing and writing.count("void main()") == 1
    # Shaders the transform cannot handle safely are refused, never guessed at.
    for broken in ("void main() {}", "#version 460 core\nvoid main() {}\n"):
        with pytest.raises(ValueError):
            lib.scene3d_motion_vertex(broken)
    with pytest.raises(ValueError):
        lib.scene3d_motion_fragment("#version 460 core\nout vec4 Colour;\nvoid main() {}\n")


def _material(rng: random.Random) -> Scene3DMaterial:
    return Scene3DMaterial((rng.random(), rng.random(), rng.random()), rng.uniform(0.05, 1.0),
                               rng.choice((0.0, 0.0, 1.0, rng.random())), rng.uniform(0.0, 1.0))


def _facing(rng: random.Random, normal) -> tuple[float, float, float]:
    """A random unit vector on the normal's side."""
    while True:
        value = _unit(rng)
        if _dot(value, normal) > 0.05:
            return value


_MATERIAL_HEAD = ("vec4 a = arg(0), b = arg(1);"
                  "SceneMaterial m = SceneMaterial(a.rgb, a.w, b.x, b.y, vec3(b.z, b.w, 0.25));")


def _material_rows(material: Scene3DMaterial) -> list[tuple[float, ...]]:
    return [(*material.albedo, material.roughness), (material.metalness, material.specular, 0.0, 0.0)]


def test_physically_based_material_terms_match(probe):
    rng = random.Random(17)
    cases = []
    for _ in range(160):
        normal = _unit(rng)
        cases.append((_material(rng), normal, _facing(rng, normal), _unit(rng), (rng.uniform(0, 3), rng.uniform(0, 3), rng.uniform(0, 3))))
    rows = [[*_material_rows(m), n, v, l, r] for m, n, v, l, r in cases]
    gpu = probe.run(_MATERIAL_HEAD + "FragColor = vec4(sceneBrdfLight(m, arg(2).xyz, arg(3).xyz, arg(4).xyz, arg(5).rgb), 0.0);",
                    rows)
    _check(gpu, [scene3d_brdf_light(m, n, v, l, r) for m, n, v, l, r in cases], tolerance=1e-3)

    terms = [(rng.random(), rng.uniform(0.045, 1.0), rng.random(), rng.random()) for _ in range(128)]
    gpu = probe.run("vec4 a = arg(0); FragColor = vec4(sceneGgx(a.x, a.y), sceneSmith(a.z, a.w, a.y), 0.0, 0.0);",
                    [[t] for t in terms])
    _check(gpu, [(scene3d_ggx(nh, r), scene3d_smith(nv, nl, r)) for nh, r, nv, nl in terms], tolerance=1e-3)

    environment = [((rng.random(), rng.random(), rng.random()), rng.random(), rng.uniform(1e-4, 1.0)) for _ in range(96)]
    gpu = probe.run("vec4 a = arg(0), b = arg(1); FragColor = vec4(sceneEnvironmentBrdf(a.rgb, b.x, b.y), 0.0);",
                    [[f0, (r, nv)] for f0, r, nv in environment])
    _check(gpu, [scene3d_environment_brdf(*e) for e in environment])

    lit = [(_material(rng), _unit(rng), (rng.uniform(-1, 1), rng.uniform(-0.5, 0.5), rng.uniform(-0.3, 1.0)),
            (rng.uniform(0, 3),) * 3, (rng.uniform(0, 0.4),) * 3) for _ in range(96)]
    lit = [(dataclasses.replace(m, emissive=(0.0, 0.0, 0.25)), n, w, k, am) for m, n, w, k, am in lit]
    gpu = probe.run(_MATERIAL_HEAD + "FragColor = vec4(sceneMaterialLit(m, arg(2).xyz, arg(3).xyz, arg(4).rgb, arg(5).rgb), 0.0);",
                    [[*_material_rows(m), n, w, k, am] for m, n, w, k, am in lit])
    _check(gpu, [scene3d_material_lit(m, n, w, k, am) for m, n, w, k, am in lit], tolerance=1e-3)


def test_lights_match_and_end_where_they_should(probe):
    rng = random.Random(23)
    lights = []
    for _ in range(120):
        kind = rng.choice((0, 1, 2))
        inner = rng.uniform(0.6, 0.95)
        lights.append((Scene3DLight(kind, (rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(0.2, 2.0)),
                                        (rng.uniform(0, 2), rng.uniform(0, 2), rng.uniform(0, 2)), rng.uniform(0.5, 3.0),
                                        _unit(rng), inner, inner - rng.uniform(0.05, 0.4)),
                       (rng.uniform(-1, 1), rng.uniform(-0.5, 0.5), rng.uniform(-0.2, 0.5))))
    body = ("vec4 a = arg(0), b = arg(1), c = arg(2), d = arg(3);"
            "SceneLight light = SceneLight(int(a.w + 0.5), a.xyz, b.rgb, b.w, c.xyz, c.w, d.w);"
            "vec3 l; vec3 radiance = sceneLightAt(light, d.xyz, l);")
    rows = [[(*light.vector, light.kind), (*light.colour, light.range), (*light.axis, light.cos_inner),
             (*world, light.cos_outer)] for light, world in lights]
    expected = [scene3d_light_at(light, world) for light, world in lights]
    _check(probe.run(body + "FragColor = vec4(radiance, 0.0);", rows), [r for _l, r in expected], tolerance=1e-3)
    _check(probe.run(body + "FragColor = vec4(l, 0.0);", rows), [l for l, _r in expected])

    point = Scene3DLight(1, (0.0, 0.0, 1.0), (1.0, 1.0, 1.0), 0.5)
    assert scene3d_light_at(point, (0.0, 0.0, 0.4))[1] == (0.0, 0.0, 0.0)          # beyond range: nothing
    spot = Scene3DLight(2, (0.0, 0.0, 1.0), (1.0, 1.0, 1.0), 4.0, (0.0, 0.0, -1.0), 0.95, 0.9)
    assert scene3d_light_at(spot, (0.9, 0.0, 0.0))[1] == (0.0, 0.0, 0.0)          # outside the cone
    assert scene3d_light_at(spot, (0.0, 0.0, 0.0))[1][0] > 0.5                     # on its axis


def test_materials_behave_physically():
    n, v = (0.0, 0.0, 1.0), _normalize((0.3, 0.0, 1.0))
    l = _normalize((-0.3, 0.0, 1.0))                                                 # the mirror direction
    rough = scene3d_brdf_light(Scene3DMaterial((0.5,) * 3, 0.8, 0.0), n, v, l, (1.0,) * 3)
    glossy = scene3d_brdf_light(Scene3DMaterial((0.5,) * 3, 0.2, 0.0), n, v, l, (1.0,) * 3)
    assert glossy[0] > rough[0]                                                          # a sharper highlight peak
    metal = Scene3DMaterial((0.9, 0.5, 0.2), 0.5, 1.0)
    away = scene3d_brdf_light(metal, n, v, _normalize((0.9, 0.0, 0.2)), (1.0,) * 3)
    assert away[0] > away[2]                                                             # a metal's tint is its colour
    assert scene3d_brdf_light(metal, n, v, (0.0, 0.0, -1.0), (1.0,) * 3) == (0.0, 0.0, 0.0)  # lit from behind
    # A white, rough dielectric lit head-on reflects most of what arrives and never more.
    white = Scene3DMaterial((1.0,) * 3, 1.0, 0.0)
    total = 0.0
    for i in range(64):
        for j in range(16):
            theta, phi = (i + 0.5) / 64 * math.pi / 2, (j + 0.5) / 16 * 2 * math.pi
            direction = (math.sin(theta) * math.cos(phi), math.sin(theta) * math.sin(phi), math.cos(theta))
            total += scene3d_brdf_light(white, n, direction, n, (1.0,) * 3)[0] * math.cos(theta) * math.sin(theta) \
                * (math.pi / 2 / 64) * (2 * math.pi / 16)
    assert 0.8 < total < 1.0
