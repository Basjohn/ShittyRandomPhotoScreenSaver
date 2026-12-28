"""Shared optics for transparent 3D surfaces (§4A G3B): exact Fresnel, thin-film interference, refraction through a
sphere. Import-safe GLSL (no GL).

* ``sceneFresnelDielectric(cosIncident, eta)``: the exact unpolarised Fresnel reflectance at a smooth interface,
  ``eta`` = outside index / inside index along the incident ray (water into air is 1.33). Past the critical angle the
  light is totally reflected (1): the bright rim of an air bubble under water.
* ``sceneThinFilm(cosIncident, thicknessNm, filmIor, outsideIor)``: the RGB reflectance of a thin film (a soap or oil
  layer) from two-beam interference with the phase shift of the film's inner reflection, sampled at seven
  wavelengths and folded into RGB with smooth spectral weights, so fringes run through the familiar magenta, gold,
  green and blue as the thickness or angle changes; 0 thickness gives no colour.
* ``sceneSphereRefraction(ray, normal, eta, exitNormal)``: the direction a ray leaves a homogeneous sphere after refracting in at
  its front surface (normal ``normal``) and out at the back, for consumers that bend what they see through a sphere
  (an air bubble in water diverges the view: the background through it appears shrunk); a ray totally reflected
  inside returns the in-sphere reflection instead. Also returns its matching unit-sphere exit point/normal.
* ``sceneSpherePaths(ray, normal, eta, reflected, transmitted, bounced)``: the three ways light reaches the eye from
  a homogeneous sphere at one point of its front surface, with their exact Fresnel weights (returned as
  (reflected, transmitted, bounced)): mirrored off the front surface (F, 1 past the critical angle: the mirror band
  round an air bubble in water), refracted in and out through the back (``(1-F)^2``), and refracted in, mirrored
  once off the inside of the back and refracted out (``(1-F)^2 F``: the bright inner arc of a glass ball). A
  consumer looks each direction up in its scene (a ``SceneProbe``) and sums them by weight; the rest of the light
  (further bounces) is under ``F^2`` and left out. By symmetry the back surface meets the ray at its entry angle, so
  one Fresnel serves every crossing.
* ``sceneHollowRay(origin, ray, outerRadius, innerRadius)`` and ``sceneHollowSphereNext(at, outerRadius, innerRadius,
  iors, path, point)``: a ray traced through a hollow
  sphere (a shell between two concentric spheres round the origin; ``iors`` = (outside, shell, core)), from an
  ``origin`` in the outside, shell or core medium. At every interface the ray splits by exact Fresnel: the reflected share is handed back
  as a path (its direction, weight) and the refracted share is followed; past the critical angle the ray is totally
  reflected and followed without loss, so light that enters a glass wall near the silhouette is guided round inside
  it (the bright, warped band of a glass bubble) and the edge of the core shows as an inner line. The ray that
  finally leaves is the last path. Each call finds one path (``path.xyz`` direction, ``.w`` weight; the weights sum to
  at most 1; ``point`` its local interface/exit origin) and says whether more follow, eight at most: a consumer weighs
  each as it comes and never holds them all, for an array of them lies in the card's slow memory.
  A consumer looks each direction up in its scene (a ``SceneProbe``), or evaluates a positional source there.
"""
from __future__ import annotations

# Seven wavelengths (nm) and their smooth RGB weights (each column sums to one over the samples).
_WAVELENGTHS = (440.0, 480.0, 520.0, 560.0, 600.0, 640.0, 680.0)
_WEIGHTS = ((0.06, 0.00, 0.62), (0.00, 0.10, 0.38), (0.00, 0.40, 0.00), (0.10, 0.38, 0.00),
            (0.32, 0.12, 0.00), (0.32, 0.00, 0.00), (0.20, 0.00, 0.00))

SCENE3D_OPTICS_GLSL = """
#ifndef SCENE3D_OPTICS_GLSL
#define SCENE3D_OPTICS_GLSL
float sceneFresnelDielectric(float cosIncident, float eta) {
    float c = clamp(cosIncident, 0.0, 1.0);
    float sinT2 = eta * eta * (1.0 - c * c);
    if (sinT2 >= 1.0) return 1.0;                       // total internal reflection
    float cosT = sqrt(1.0 - sinT2);
    float rs = (eta * c - cosT) / max(eta * c + cosT, 1e-6);
    float rp = (c - eta * cosT) / max(c + eta * cosT, 1e-6);
    return 0.5 * (rs * rs + rp * rp);
}
const float SCENE_FILM_WAVELENGTHS[7] = float[7](%s);
const vec3 SCENE_FILM_WEIGHTS[7] = vec3[7](%s);
vec3 sceneThinFilm(float cosIncident, float thicknessNm, float filmIor, float outsideIor) {
    float c = clamp(cosIncident, 0.0, 1.0);
    float sinT2 = (outsideIor / filmIor) * (outsideIor / filmIor) * (1.0 - c * c);
    float cosT = sqrt(max(1.0 - sinT2, 0.0));
    float r = sceneFresnelDielectric(c, outsideIor / filmIor);
    vec3 colour = vec3(0.0);
    for (int i = 0; i < 7; ++i) {
        // Path difference 2 n d cos(t); the inner reflection adds half a wave.
        float phase = 6.28318530718 * (2.0 * filmIor * thicknessNm * cosT / SCENE_FILM_WAVELENGTHS[i] + 0.5);
        float reflectance = 2.0 * r * (1.0 + cos(phase)) / max(1.0 + r * r + 2.0 * r * cos(phase), 1e-6);
        colour += SCENE_FILM_WEIGHTS[i] * reflectance;
    }
    return colour;
}
vec3 sceneSphereRefraction(vec3 ray, vec3 normal, float eta, out vec3 exitNormal) {
    exitNormal = normal;
    vec3 inside = refract(ray, normal, eta);
    if (dot(inside, inside) < 1e-8) return reflect(ray, normal);
    // The chord through the sphere is symmetric: leaving, the ray meets the surface at the angle it entered with.
    exitNormal = reflect(normal, inside);          // outward at the exit point
    vec3 leaving = refract(inside, -exitNormal, 1.0 / eta);
    return dot(leaving, leaving) < 1e-8 ? reflect(inside, -exitNormal) : leaving;
}
float sceneShellHit(vec3 o, vec3 d, float r) {
    float b = dot(o, d);
    float c = dot(o, o) - r * r;
    float h = b * b - c;
    if (h < 0.0) return -1.0;
    h = sqrt(h);
    float t0 = -b - h, t1 = -b + h;
    float eps = 1e-5 * r;
    return t0 > eps ? t0 : (t1 > eps ? t1 : -1.0);
}
struct SceneHollowRay {
    vec3 place;                                          // where it met glass last
    vec3 way;
    int region;                                          // 0 outside, 1 in the wall, 2 in the core
    float weight;                                        // the light it still carries
    int found;
    int steps;
};
SceneHollowRay sceneHollowRay(vec3 origin, vec3 ray, float outerRadius, float innerRadius) {
    float startRadius = length(origin);
    int region = startRadius >= outerRadius ? 0 : (innerRadius > 0.0 && startRadius < innerRadius ? 2 : 1);
    return SceneHollowRay(origin, normalize(ray), region, 1.0, 0, 0);
}
bool sceneHollowSphereNext(inout SceneHollowRay at, float outerRadius, float innerRadius, vec3 iors,
                           out vec4 path, out vec3 point) {
    while (at.steps < 12) {
        ++at.steps;
        float tOuter = at.region <= 1 ? sceneShellHit(at.place, at.way, outerRadius) : -1.0;
        float tInner = at.region >= 1 && innerRadius > 0.0 ? sceneShellHit(at.place, at.way, innerRadius) : -1.0;
        if (at.region == 0 && tOuter < 0.0) break;
        bool inner = tInner > 0.0 && (tOuter < 0.0 || tInner < tOuter);
        float tHit = inner ? tInner : tOuter;
        if (tHit < 0.0) break;
        vec3 p = at.place + at.way * tHit;
        vec3 outward = normalize(p);
        bool entering = dot(at.way, outward) < 0.0;     // moving inward through this surface
        vec3 facing = entering ? outward : -outward;
        int next = inner ? (entering ? 2 : 1) : (entering ? 1 : 0);
        float n1 = at.region == 0 ? iors.x : (at.region == 1 ? iors.y : iors.z);
        float n2 = next == 0 ? iors.x : (next == 1 ? iors.y : iors.z);
        float eta = n1 / n2;
        float f = sceneFresnelDielectric(dot(-at.way, facing), eta);
        vec3 mirrored = reflect(at.way, facing);
        at.place = p;
        if (f >= 1.0) {                                  // totally reflected: followed without loss
            at.way = mirrored;
            continue;
        }
        path = vec4(mirrored, at.weight * f);
        point = p;
        at.weight *= 1.0 - f;
        at.way = normalize(refract(at.way, facing, eta));
        at.region = next;
        if (at.region == 0) at.steps = 12;               // out again: only what it carries is left
        if (at.found < 7) { ++at.found; return true; }
    }
    path = vec4(at.way, at.weight);
    point = at.place;
    return false;
}
vec3 sceneSpherePaths(vec3 ray, vec3 normal, float eta, out vec3 reflected, out vec3 transmitted, out vec3 bounced) {
    float f = sceneFresnelDielectric(dot(-ray, normal), eta);
    reflected = reflect(ray, normal);
    vec3 inside = refract(ray, normal, eta);
    if (f >= 1.0 || dot(inside, inside) < 1e-8) {
        transmitted = reflected;
        bounced = reflected;
        return vec3(1.0, 0.0, 0.0);
    }
    inside = normalize(inside);
    vec3 exitNormal = reflect(normal, inside);                  // outward at the back
    transmitted = normalize(refract(inside, -exitNormal, 1.0 / eta));
    vec3 back = reflect(inside, exitNormal);                    // mirrored off the inside of the back
    vec3 secondNormal = reflect(exitNormal, back);
    bounced = normalize(refract(back, -secondNormal, 1.0 / eta));
    float t = 1.0 - f;
    return vec3(f, t * t, t * t * f);
}
#endif
""" % (", ".join(f"{w:.1f}" for w in _WAVELENGTHS), ", ".join(f"vec3({r:.2f}, {g:.2f}, {b:.2f})" for r, g, b in _WEIGHTS))


__all__ = ["SCENE3D_OPTICS_GLSL"]
