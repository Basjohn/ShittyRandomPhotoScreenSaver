"""The shared 3D shaders' maths a second time, in Python: the tests hold the GLSL to it (``rendering/gl_programs/
scene3d_optics.py``, ``_sky``, ``_spheres``, ``_water``). The product draws with the GLSL alone."""
from __future__ import annotations

import math

from core.sky_lattice import MASK32, X, Y, Z
from rendering.gl_programs.scene3d_optics import _WAVELENGTHS, _WEIGHTS

# --- scene3d.py ---


def _mix_bits(x: int) -> int:
    x &= MASK32
    x ^= x >> 16
    x = (x * 0x7FEB352D) & MASK32
    x ^= x >> 15
    x = (x * 0x846CA68B) & MASK32
    x ^= x >> 16
    return x


def scene3d_random(key: int, salt: int, seed: int) -> float:
    """CPU mirror of ``sceneRandom`` (exact 32-bit integer arithmetic)."""
    inner = _mix_bits((seed * 0x85EBCA6B + salt) & MASK32)
    return _mix_bits(((key * 0x9E3779B9) & MASK32) ^ inner) / 4294967295.0


# --- scene3d_optics.py ---
Vec3 = tuple[float, float, float]


def scene3d_fresnel_dielectric(cos_incident: float, eta: float) -> float:
    """CPU mirror of ``sceneFresnelDielectric``."""
    c = max(0.0, min(1.0, cos_incident))
    sin_t2 = eta * eta * (1.0 - c * c)
    if sin_t2 >= 1.0:
        return 1.0
    cos_t = math.sqrt(1.0 - sin_t2)
    rs = (eta * c - cos_t) / max(eta * c + cos_t, 1e-6)
    rp = (c - eta * cos_t) / max(c + eta * cos_t, 1e-6)
    return 0.5 * (rs * rs + rp * rp)


def scene3d_thin_film(cos_incident: float, thickness_nm: float, film_ior: float, outside_ior: float) -> Vec3:
    """CPU mirror of ``sceneThinFilm``."""
    c = max(0.0, min(1.0, cos_incident))
    ratio = outside_ior / film_ior
    cos_t = math.sqrt(max(1.0 - ratio * ratio * (1.0 - c * c), 0.0))
    r = scene3d_fresnel_dielectric(c, ratio)
    colour = [0.0, 0.0, 0.0]
    for wavelength, weight in zip(_WAVELENGTHS, _WEIGHTS):
        phase = 2.0 * math.pi * (2.0 * film_ior * thickness_nm * cos_t / wavelength + 0.5)
        reflectance = 2.0 * r * (1.0 + math.cos(phase)) / max(1.0 + r * r + 2.0 * r * math.cos(phase), 1e-6)
        for channel in range(3):
            colour[channel] += weight[channel] * reflectance
    return colour[0], colour[1], colour[2]


def _refract(i, n, eta):
    d = sum(a * b for a, b in zip(n, i))
    k = 1.0 - eta * eta * (1.0 - d * d)
    if k < 0.0:
        return (0.0, 0.0, 0.0)
    s = eta * d + math.sqrt(k)
    return tuple(eta * a - s * b for a, b in zip(i, n))


def _reflect(i, n):
    d = sum(a * b for a, b in zip(n, i))
    return tuple(a - 2.0 * d * b for a, b in zip(i, n))


def _normalize(v):
    length = math.sqrt(sum(a * a for a in v))
    return tuple(a / length for a in v)


def _shell_hit(o, d, r):
    b = sum(a * c for a, c in zip(o, d))
    c = sum(a * a for a in o) - r * r
    h = b * b - c
    if h < 0.0:
        return -1.0
    h = math.sqrt(h)
    t0, t1 = -b - h, -b + h
    eps = 1e-5 * r
    return t0 if t0 > eps else (t1 if t1 > eps else -1.0)


def scene3d_hollow_sphere_trace(origin, ray, outer_radius, inner_radius, iors):
    """CPU mirror of ``sceneHollowSphereNext``, every path in a list: (direction, weight, local point) paths."""
    o, d = tuple(origin), _normalize(ray)
    start_radius = math.sqrt(sum(v*v for v in o))
    region = 0 if start_radius >= outer_radius else (2 if inner_radius > 0 and start_radius < inner_radius else 1)
    weight, paths = 1.0, []
    for _step in range(12):
        t_outer = _shell_hit(o, d, outer_radius) if region <= 1 else -1.0
        t_inner = _shell_hit(o, d, inner_radius) if region >= 1 and inner_radius > 0.0 else -1.0
        if region == 0 and t_outer < 0.0:
            break
        inner = t_inner > 0.0 and (t_outer < 0.0 or t_inner < t_outer)
        t_hit = t_inner if inner else t_outer
        if t_hit < 0.0:
            break
        p = tuple(a + b * t_hit for a, b in zip(o, d))
        outward = _normalize(p)
        entering = sum(a * b for a, b in zip(d, outward)) < 0.0
        facing = outward if entering else tuple(-a for a in outward)
        nxt = (2 if entering else 1) if inner else (1 if entering else 0)
        eta = iors[region] / iors[nxt]
        f = scene3d_fresnel_dielectric(-sum(a * b for a, b in zip(d, facing)), eta)
        mirrored = _reflect(d, facing)
        if f >= 1.0:
            d, o = mirrored, p
            continue
        if len(paths) < 7:
            paths.append((mirrored, weight * f, p))
        weight *= 1.0 - f
        d, o, region = _normalize(_refract(d, facing, eta)), p, nxt
        if region == 0:
            break
    paths.append((d, weight, o))
    return paths


def scene3d_sphere_paths(ray, normal, eta):
    """CPU mirror of ``sceneSpherePaths``: ((F, T, B) weights, reflected, transmitted, bounced)."""
    f = scene3d_fresnel_dielectric(-sum(a * b for a, b in zip(ray, normal)), eta)
    reflected = _reflect(ray, normal)
    inside = _refract(ray, normal, eta)
    if f >= 1.0 or sum(a * a for a in inside) < 1e-8:
        return (1.0, 0.0, 0.0), reflected, reflected, reflected
    inside = _normalize(inside)
    exit_normal = _reflect(normal, inside)
    transmitted = _normalize(_refract(inside, tuple(-a for a in exit_normal), 1.0 / eta))
    back = _reflect(inside, exit_normal)
    second = _reflect(exit_normal, back)
    bounced = _normalize(_refract(back, tuple(-a for a in second), 1.0 / eta))
    t = 1.0 - f
    return (f, t * t, t * t * f), reflected, transmitted, bounced


# --- scene3d_sky.py ---
def _u32(value: int) -> int:
    return value & MASK32


def _lattice2(cx: int, cy: int, seed: int) -> float:
    return scene3d_random(_u32(cx * X) ^ _u32(cy * Y), 0, seed)


def _lattice3(cx: int, cy: int, cz: int, seed: int) -> float:
    return scene3d_random(_u32(cx * X) ^ _u32(cy * Y) ^ _u32(cz * Z), 1, seed)


def _smooth(f: float) -> float:
    return f * f * (3.0 - 2.0 * f)


def _mix(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def sky_noise2(x: float, y: float, seed: int) -> float:
    """CPU mirror of ``skyNoise2``."""
    cx, cy = math.floor(x), math.floor(y)
    ux, uy = _smooth(x - cx), _smooth(y - cy)
    a, b = _lattice2(cx, cy, seed), _lattice2(cx + 1, cy, seed)
    d, e = _lattice2(cx, cy + 1, seed), _lattice2(cx + 1, cy + 1, seed)
    return _mix(_mix(a, b, ux), _mix(d, e, ux), uy)


def sky_noise3(x: float, y: float, z: float, seed: int) -> float:
    """CPU mirror of ``skyNoise3``."""
    cx, cy, cz = math.floor(x), math.floor(y), math.floor(z)
    ux, uy, uz = _smooth(x - cx), _smooth(y - cy), _smooth(z - cz)
    x00 = _mix(_lattice3(cx, cy, cz, seed), _lattice3(cx + 1, cy, cz, seed), ux)
    x10 = _mix(_lattice3(cx, cy + 1, cz, seed), _lattice3(cx + 1, cy + 1, cz, seed), ux)
    x01 = _mix(_lattice3(cx, cy, cz + 1, seed), _lattice3(cx + 1, cy, cz + 1, seed), ux)
    x11 = _mix(_lattice3(cx, cy + 1, cz + 1, seed), _lattice3(cx + 1, cy + 1, cz + 1, seed), ux)
    return _mix(_mix(x00, x10, uy), _mix(x01, x11, uy), uz)


def sky_fbm2(x: float, y: float, octaves: int, seed: int) -> float:
    """CPU mirror of ``skyFbm2``."""
    total = amplitude_sum = 0.0
    amplitude = 0.5
    for octave in range(octaves):
        total += amplitude * sky_noise2(x, y, seed + octave)
        amplitude_sum += amplitude
        # GLSL mat2(a, b, c, d) is column-major: columns (a, b) and (c, d).
        x, y = (0.8 * x - 0.6 * y) * 2.03 + 17.1, (0.6 * x + 0.8 * y) * 2.03 + 9.4
        amplitude *= 0.5
    return total / amplitude_sum


def sky_fbm3(x: float, y: float, z: float, octaves: int, seed: int) -> float:
    """CPU mirror of ``skyFbm3``."""
    total = amplitude_sum = 0.0
    amplitude = 0.5
    for octave in range(octaves):
        total += amplitude * sky_noise3(x, y, z, seed + octave)
        amplitude_sum += amplitude
        x, y, z = ((0.00 * x + 0.80 * y + 0.60 * z) * 2.03 + 17.1,
                   (-0.80 * x + 0.36 * y - 0.48 * z) * 2.03 + 9.4,
                   (-0.60 * x - 0.48 * y + 0.64 * z) * 2.03 + 4.7)
        amplitude *= 0.5
    return total / amplitude_sum


# --- scene3d_spheres.py ---
def _sub(a: Vec3, b: Vec3) -> Vec3:
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def _dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def scene3d_sphere_corner(centre: Vec3, radius: float, blur: float, corner: tuple[float, float]) -> Vec3:
    """CPU mirror of ``sceneSphereCorner``."""
    reach = radius + max(blur, 0.0)
    d = math.sqrt(_dot(centre, centre))
    if d <= reach * 1.0001:
        return centre
    to_eye = (-centre[0] / d, -centre[1] / d, -centre[2] / d)
    up = (1.0, 0.0, 0.0) if abs(to_eye[1]) > 0.99 else (0.0, 1.0, 0.0)
    u = _normalize(_cross(up, to_eye))
    v = _cross(to_eye, u)
    half = reach * d / math.sqrt(d * d - reach * reach)
    return tuple(centre[i] + (u[i] * corner[0] + v[i] * corner[1]) * half for i in range(3))


def scene3d_sphere_facing_ray(centre: Vec3, reach: float, corner: tuple[float, float]) -> Vec3:
    """CPU mirror of ``sceneSphereFacingRay``."""
    d = math.sqrt(_dot(centre, centre))
    axis = (centre[0] / d, centre[1] / d, centre[2] / d)
    to_eye = (-axis[0], -axis[1], -axis[2])
    up = (1.0, 0.0, 0.0) if abs(to_eye[1]) > 0.99 else (0.0, 1.0, 0.0)
    u = _normalize(_cross(up, to_eye))
    v = _cross(to_eye, u)
    tan_a = reach / math.sqrt(max(d * d - reach * reach, 1e-8))
    return _normalize(tuple(axis[i] + (u[i] * corner[0] + v[i] * corner[1]) * tan_a for i in range(3)))


def scene3d_sphere_ray(ray: Vec3, centre: Vec3, radius: float) -> tuple[bool, float, float]:
    """CPU mirror of ``sceneSphereRay``: (hit, tNear, tFar)."""
    b = _dot(centre, ray)
    nx = centre[0] - ray[0] * b
    ny = centre[1] - ray[1] * b
    nz = centre[2] - ray[2] * b
    h = radius * radius - (nx * nx + ny * ny + nz * nz)
    if h < 0.0:
        return False, b, b
    h = math.sqrt(h)
    return b + h > 0.0, b - h, b + h


def scene3d_smooth_min(a: float, b: float, blend: float) -> float:
    """CPU mirror of ``sceneSmoothMin``."""
    if blend <= 0.0:
        return min(a, b)
    h = max(blend - abs(a - b), 0.0) / blend
    return min(a, b) - h * h * blend * 0.25


def scene3d_cluster_distance(p: Vec3, spheres, blend: float) -> float:
    """CPU mirror of ``sceneClusterDistance`` (spheres: [(x, y, z, r), ...], up to four)."""
    distances = [math.sqrt(_dot(_sub(p, s[:3]), _sub(p, s[:3]))) - s[3] for s in spheres]
    d = distances[0]
    for other in distances[1:]:
        d = scene3d_smooth_min(d, other, blend)
    return d


# --- scene3d_water.py ---
_GOLDEN = 2.39996322972865332


def water_waves(x: float, z: float, t: float, choppiness: float) -> tuple[float, float, float]:
    """CPU mirror of ``waterWaves``."""
    height = gx = gz = 0.0
    wavelength = 1.0
    for i in range(8):
        angle = i * _GOLDEN
        dx, dz = math.cos(angle), math.sin(angle)
        k = 2.0 * math.pi / wavelength
        amplitude = wavelength * 0.035 * choppiness
        phase = k * (dx * x + dz * z) - math.sqrt(9.81 * k) * t
        height += amplitude * math.sin(phase)
        gx += amplitude * k * math.cos(phase) * dx
        gz += amplitude * k * math.cos(phase) * dz
        wavelength *= 0.74
    return height, gx, gz


def _cell_point(cx: int, cy: int, t: float, seed: int) -> tuple[float, float]:
    key = ((cx * 0x8DA6B343) & 0xFFFFFFFF) ^ ((cy * 0xD8163841) & 0xFFFFFFFF)
    bx, by = scene3d_random(key, 2, seed), scene3d_random(key, 3, seed)
    speed = 0.6 + 0.8 * scene3d_random(key, 4, seed)
    turn = 2.0 * math.pi * scene3d_random(key, 5, seed)
    return (cx + 0.5 + 0.38 * math.sin(t * speed + turn + bx * 2.0 * math.pi),
            cy + 0.5 + 0.38 * math.cos(t * speed * 0.83 + turn + by * 2.0 * math.pi))


def _cell_edge(x: float, y: float, t: float, seed: int) -> float:
    cx, cy = math.floor(x), math.floor(y)
    f1 = f2 = 9.0
    for oy in (-1, 0, 1):
        for ox in (-1, 0, 1):
            px, py = _cell_point(cx + ox, cy + oy, t, seed)
            d = math.hypot(x - px, y - py)
            if d < f1:
                f1, f2 = d, f1
            elif d < f2:
                f2 = d
    return f2 - f1


def water_caustics(x: float, y: float, t: float) -> float:
    """CPU mirror of ``waterCaustics``."""
    coarse = math.exp(-_cell_edge(x, y, t * 0.9, 61) * 9.0)
    fine = math.exp(-_cell_edge(x * 2.3 + 3.7, y * 2.3 + 1.1, t * 1.4, 67) * 11.0)
    return max(0.0, min(1.0, 0.65 * coarse + 0.45 * fine * (0.4 + 0.6 * coarse)))


def water_shaft_pattern(x: float, y: float, t: float) -> float:
    """CPU mirror of ``waterShaftPattern``."""
    def smooth(e0, e1, v):
        u = max(0.0, min(1.0, (v - e0) / (e1 - e0)))
        return u * u * (3.0 - 2.0 * u)
    a = sky_noise2(x * 2.1 + t * 0.12, y * 2.1 - t * 0.07, 71)
    b = sky_noise2(x * 5.3 - t * 0.2, y * 5.3 + t * 0.15, 73)
    return smooth(0.58, 0.82, a * 0.65 + b * 0.35) + 0.35 * smooth(0.7, 0.9, b)


def water_ripples(x: float, y: float, t: float, footprint: float) -> float:
    """CPU mirror of ``waterRipples``."""
    def smooth(e0, e1, v):
        u = max(0.0, min(1.0, (v - e0) / (e1 - e0)))
        return u * u * (3.0 - 2.0 * u)
    h, amplitude, wavelength = 0.0, 0.5, 3.0
    qx, qy = x, y
    for i in range(6):
        fade = 1.0 - smooth(0.35, 0.8, footprint / wavelength)
        dx, dy = 0.9 * t * (0.6 + 0.25 * i), 0.35 * t * (0.6 + 0.25 * i)
        h += amplitude * fade * (sky_noise2((qx + dx) / wavelength, (qy + dy) / wavelength * 1.7, 90 + i) - 0.5)
        amplitude *= 0.55
        wavelength *= 0.52
        qx, qy = 0.8 * qx - 0.6 * qy, 0.6 * qx + 0.8 * qy
    return h


def _smoothstep(e0: float, e1: float, v: float) -> float:
    u = max(0.0, min(1.0, (v - e0) / (e1 - e0)))
    return u * u * (3.0 - 2.0 * u)


def water_seabed(x: float, y: float, t: float, caustic_strength: float) -> tuple[float, float]:
    """CPU mirror of ``waterSeabed``."""
    cx, cy = math.floor(x), math.floor(y)
    f1 = f2 = 9.0
    for oy in (-1, 0, 1):
        for ox in (-1, 0, 1):
            px, py = _cell_point(cx + ox, cy + oy, 0.0, 83)
            d = math.hypot(x - px, y - py)
            if d < f1:
                f1, f2 = d, f1
            elif d < f2:
                f2 = d
    dome = _smoothstep(0.0, 0.12, f2 - f1) * (1.0 - 0.45 * _smoothstep(0.1, 0.6, f1))
    grit = sky_fbm2(x * 3.7, y * 3.7, 3, 89)
    albedo = max(0.0, min(1.0, 0.12 + 0.55 * dome * (0.6 + 0.4 * grit)))
    return albedo, water_caustics(x * 0.35, y * 0.35, t) * caustic_strength


def water_wisps(x: float, y: float, t: float) -> float:
    """CPU mirror of ``waterWisps``."""
    wx = sky_fbm2(x * 0.35 + t * 0.03, y * 0.35, 3, 101)
    wy = sky_fbm2(x * 0.35 + 5.2, y * 0.35 + t * 0.02, 3, 103)
    n = sky_fbm2(x * 0.5 + (wx - 0.5) * 3.0, y * 1.6 + (wy - 0.5) * 3.0 - t * 0.05, 4, 107)
    ridge = 1.0 - abs(2.0 * n - 1.0)
    broken = _smoothstep(0.45, 0.7, sky_fbm2(x * 0.22 + t * 0.01, y * 0.22 + t * 0.01, 2, 109))
    return ridge ** 10.0 * broken
