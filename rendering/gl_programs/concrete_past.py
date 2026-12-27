"""What Concrete Rain's street keeps while its view moves (step 6e, ``Docs/Tasks/Design/Concrete_Rain.md``): a turn, a zoom or a
new size of the card never starts from the dark.

A view that changes is first drawn small, whole in one record (``concrete_street.street_text``), for as long as it moves and
``SETTLES`` records more; only then are its bands marched. The small picture says how far away everything is. Its light, and
that of the full images, is carried over from a **copy** of the last good picture, which has a size of its own and so outlives
every change of the card's; what the copy never saw keeps the small picture's own light, gathered over the records.

``progress_text``: what this record does, in one row of texels (``ROW``). ``keep_text``: the copy, made whenever a view has
twice as many samples as the last time. ``carry_text`` and ``carry_mirror_text``: the full images filled from both. The
street's bands then mix their samples into that; none ever weighs more than one in ``WORTH``."""
from __future__ import annotations

from rendering.gl_programs.concrete_view import BLOCK, HASH_GLSL, LIVE_GLSL, LOCAL, MIRROR_WIDER, VERSION, VIEW_GLSL

#: The copy's size (its layers: light, skin, both reaches) and that of its picture from under the road.
PAST, PAST_MIRROR = (1920, 1080), (960, 540)
#: The most a small picture takes, and its layers: light, skin and both reaches, once for this record and once for the last; then
#: the picture from under the road, half a side, for both.
SMALL = (640, 400, 10)
#: How many small pictures a view gets once it stands still, and the first view of all.
SETTLES, FIRST = 6, 16
#: The records the first picture of all fades in over.
FADES = 45
#: What is carried over is worth so many samples at most: a new one weighs one part in this many of it.
WORTH = 6
#: Rounds of a view's bands for each sample it wants: a place whose ray had to go on in the next round (``concrete_street``'s
#: ``march``) is a sample behind, and catches up in those past the last.
LATE = (4, 3)
#: The rounds after which a copy is made.
COPIES = (1, 2, 4, 8, 16, 32, 64, 96, 128)
#: ``progress``'s texels. 0: the view, records of it so far, how many of them are small, how far the first picture of all has
#: faded in. The copy's eye (1) and its aim, shape and samples (2). The small picture's eye (3), aim, shape and which layers
#: (4), size (5); the one before's (6 to 8). 9: whether this record draws small, whether it copies, small pictures so far.
ROW = 10

STATE_GLSL = LIVE_GLSL + "vec4 state(int k) { return imageLoad(uProgress, ivec2(k, 0)); }\n"
_OF = VIEW_GLSL.replace("u_street_eye", "gEye").replace("u_street_aim", "gAim")
for _name in ("viewTip", "viewRay", "viewPlace"):
    _OF = _OF.replace(f"{_name}(", f"{_name}Of(")
#: Another picture's view (``gEye``, ``gAim``: its shape is ``gAim.z``), and what a texel of that picture has to do with a place in
#: the world. The sky is a place 1000 m away; in a skin it is 120.
SEEN_GLSL = "vec4 gEye, gAim;\n" + _OF + """
// Whether what a texel holds is the place p, far away from that picture's eye: 1 the same surface, 0 another.
float sameAs(vec4 skin, vec3 ray, vec3 p, float far) {
    if (far > 100.0 || skin.w > 100.0) return far > 100.0 && skin.w > 100.0 ? 1.0 : 0.0;
    vec3 n = vec3(skin.x, sqrt(max(1.0 - dot(skin.xy, skin.xy), 0.0)), skin.y); float most = 0.015 + 0.010 * far, wide = 0.05 + 0.12 * far;
    return clamp((most - abs(dot(p - gEye.xyz - ray * skin.w, n))) / (0.6 * most), 0.0, 1.0) * clamp((wide - abs(skin.w - far)) / (0.6 * wide), 0.0, 1.0);
}
vec3 rayOf(ivec2 at, vec2 size, float shape) { return viewRayOf(((vec2(at) + 0.5) / size - 0.5) * vec2(1.0, 1.0 / shape)); }
bool placeOf(vec3 p, float shape, float wider, out vec2 uv, out float far) {      // where that picture, so much wider than the view, shows the place p
    vec3 way = p - gEye.xyz; far = length(way); uv = viewPlaceOf(way) * vec2(1.0, shape) / wider + 0.5;
    return dot(way, viewRayOf(vec2(0.0))) > 0.2 * far && all(greaterThanEqual(uv, vec2(0.0))) && all(lessThanEqual(uv, vec2(1.0)));
}
vec2 lowOf(vec2 low) { return 8.0 * max(floor(low / 16.0), vec2(1.0)); }      // the size of the small picture from under the road
float fromOf(vec3 v, float high) { return v.y > 1e-3 ? min((high + 0.02) / v.y, 60.0) : 60.0; }      // how far a ray from under the road runs before it is above it
"""
#: Whether a lamp itself shines before what is seen so far off along v, as wide as the lens may have drawn it: its disc is in the
#: light kept there and is no part of the place.
SHINES_GLSL = """
bool shines(vec3 o, vec3 v, float t) {
    for (int i = 0; i < LAMPS; ++i) { if (!seen(i)) continue; vec3 q = LAMP[i].at - o; float b = dot(q, v), wide = 1.2 * LAMP[i].size + 0.010 * b; if (b > 0.0 && b < t - 0.5 && dot(q, q) - b * b < wide * wide) return true; }
    return farDisc(o, v, t);
}
"""
#: What the copy shows of a place in the world: its light, skin (without the distance, which is another eye's) and both reaches.
#: The glow of the lamps before it hangs in the air, not on the place: it goes as the copy's eye had it and comes as this one has
#: it (``hung``: a street's own text).
PAST_GLSL = "vec3 hung(vec3 o, vec3 v, float t); vec3 farLights(vec3 o, vec3 v, float t); bool shines(vec3 o, vec3 v, float t);\n" + f"const vec2 PAST = vec2({PAST[0]}.0, {PAST[1]}.0);\n" + """
// The light a picture taken from gEye has of the place p, as this eye sees it; false where a lamp shines before it, then or now.
bool aired(vec3 p, inout vec3 light) {
    vec3 old = p - gEye.xyz, now = p - u_street_eye.xyz; float before = min(length(old), 120.0), t = min(length(now), 120.0); old = normalize(old); now = normalize(now);
    if (shines(gEye.xyz, old, before) || shines(u_street_eye.xyz, now, t)) return false;
    light = max(light - hung(gEye.xyz, old, before) - farLights(gEye.xyz, old, before) + hung(u_street_eye.xyz, now, t) + farLights(u_street_eye.xyz, now, t), 0.0); return true;
}
float inPast(vec3 p) {      // whether it shows it at all, by the nearest texel (gEye and gAim are the copy's)
    vec2 uv; float far; if (gEye.w <= 0.0 || !placeOf(p, gAim.z, 1.0, uv, far)) return 0.0;
    ivec2 to = min(ivec2(uv * PAST), ivec2(PAST) - 1); return sameAs(texelFetch(uPast, ivec3(to, 1), 0), rayOf(to, PAST, gAim.z), p, far);
}
float gSure;      // how much of what lies round it there is the place too: 1 all of it
bool remembered(vec3 p, out vec4 light, out vec4 skin, out vec4 ra, out vec4 rb) {
    light = skin = ra = rb = vec4(0.0); gEye = state(1); gAim = state(2); vec2 uv; float far, all = 0.0, worth = 0.0; if (gEye.w <= 0.0 || !placeOf(p, gAim.z, 1.0, uv, far)) return false;
    vec2 at = uv * PAST - 0.5, f = fract(at); ivec2 c = ivec2(floor(at));
    for (int i = 0; i < 4; ++i) {
        ivec2 to = clamp(c + ivec2(i & 1, i >> 1), ivec2(0), ivec2(PAST) - 1); vec4 one = texelFetch(uPast, ivec3(to, 1), 0), l;
        float w = ((i & 1) == 0 ? 1.0 - f.x : f.x) * ((i >> 1) == 0 ? 1.0 - f.y : f.y) * sameAs(one, rayOf(to, PAST, gAim.z), p, far); if (w <= 0.0) continue;
        l = texelFetch(uPast, ivec3(to, 0), 0); if (worthOf(l.a) < 1.0) continue; worth += w * worthOf(l.a); l.a = liveOf(l.a); light += w * l; skin += w * one; ra += w * texelFetch(uPast, ivec3(to, 2), 0); rb += w * texelFetch(uPast, ivec3(to, 3), 0); all += w;
    }
    gSure = all; if (all < 0.08) return false;
    light /= all; light.a = valued(light.a, worth / all + 0.5); skin /= all; ra /= all; rb /= all; return aired(p, light.rgb);
}
// How far along v from o the copy's own surface lies, near ``from`` (at most ``most`` away); false where it shows none there. It may
// be past that surface's edge, where only its tangent goes on: so ask ``gThere``, whether it is as far from the copy's eye as what the
// copy has there, or ``remembered`` and ``gSure``.
bool gThere;
bool pastAlong(vec3 o, vec3 v, float from, float most, out float t) {
    gEye = state(1); gAim = state(2); t = from; if (gEye.w <= 0.0) return false;
    for (int i = 0; i < 3; ++i) {      // the plane the copy has at this place, met by the ray; then what it has there
        vec3 p = o + v * t; vec2 uv; float far; if (!placeOf(p, gAim.z, 1.0, uv, far)) return false;
        ivec2 to = min(ivec2(uv * PAST), ivec2(PAST) - 1); vec4 skin = texelFetch(uPast, ivec3(to, 1), 0); if (skin.w > 100.0) return false;
        vec3 n = vec3(skin.x, sqrt(max(1.0 - dot(skin.xy, skin.xy), 0.0)), skin.y); float down = dot(v, n); if (abs(down) < 0.02) return false;
        t += dot(gEye.xyz + rayOf(to, PAST, gAim.z) * skin.w - p, n) / down; if (abs(t - from) > most) return false;
    }
    vec2 uv; float far; if (!placeOf(o + v * t, gAim.z, 1.0, uv, far)) return false;
    gThere = abs(texelFetch(uPast, ivec3(min(ivec2(uv * PAST), ivec2(PAST) - 1), 1), 0).w - far) < 0.01 + 0.01 * far; return true;
}
"""
#: What the copy's picture from under the road shows of a place (as high above the road as it is mirrored below it), and how
#: surely (x of 1): never where the road shows itself, far off and flat: that is another thing to each eye.
PAST_MIRROR_GLSL = f"const float WIDER = {MIRROR_WIDER!r};\n" + """
float pastMirror(vec3 p, out vec3 light) {
    light = vec3(0.0); gEye = state(1); gAim = state(2); vec2 to; float far; vec3 under = p * vec3(1.0, -1.0, 1.0); if (gEye.w <= 0.0 || !placeOf(under, gAim.z, WIDER, to, far)) return 0.0;
    vec4 old = textureLod(uPastMirror, to, 0.0); vec2 in_ = min(to, 1.0 - to); light = old.rgb;
    return smoothstep(0.0, 0.02, min(in_.x, in_.y)) * smoothstep(0.15, 0.45, p.y) * (1.0 - smoothstep(0.10 * far, 0.25 * far, abs(fromOf(-normalize(under - gEye.xyz), gEye.y) + min(old.a, 100.0) - far)));
}
"""


#: What is thinner than the small picture's texels and hangs in the air, by its own shape: each cable hangs in an upright plane,
#: which a ray meets once. ``FROM``, ``TILL`` and ``HANGS`` (how far through, how thick) are the street's own numbers.
_WIRE_GLSL = """
bool wire(int i, vec3 o, vec3 v, float more, out float t, out float off, out vec3 along) {      // how far along v it passes cable i (or where that would go on, by ``more`` of its length), by how much, and which way that runs there
    vec3 way = TILL[i] - FROM[i], n = vec3(way.z, 0.0, -way.x); float down = dot(v, n); t = off = 1e9; along = vec3(1.0, 0.0, 0.0); if (abs(down) < 1e-4) return false;
    t = dot(FROM[i] - o, n) / down; if (t <= 0.0) return false;
    vec3 p = o + v * t; float u = (p.x - FROM[i].x) / way.x; if (u < -more || u > 1.0 + more) return false;
    along = way; along.y -= 4.0 * HANGS[i].x * (1.0 - 2.0 * u); vec3 c = cross(v, along); along = normalize(along);
    off = tallOf(i) * abs((p.y - mix(FROM[i].y, TILL[i].y, u) + 4.0 * HANGS[i].x * u * (1.0 - u)) * c.y) / length(c); return true;
}
// Whether a place of the small picture is one of them.
bool onWire(vec3 o, vec3 v, float is, float foot) { float t, off; vec3 along; for (int i = 0; i < WIRES; ++i) if (wire(i, o, v, 0.0, t, off, along) && abs(is - t) < 0.06 + 0.03 * t && off < HANGS[i].y + 1.5 * foot * t) return true; return false; }
bool wirePast(vec3 p, out vec4 light, out vec4 skin, out vec4 ra, out vec4 rb) {      // what the copy has of the cable at p
    light = skin = ra = rb = vec4(0.0); gEye = state(1); gAim = state(2); vec2 uv; float far, all = 0.0, worth = 0.0; if (gEye.w <= 0.0 || !placeOf(p, gAim.z, 1.0, uv, far)) return false; ivec2 c = ivec2(floor(uv * PAST));
    for (int y = -1; y <= 1; ++y) for (int x = -1; x <= 1; ++x) {
        ivec2 to = clamp(c + ivec2(x, y), ivec2(0), ivec2(PAST) - 1); vec4 one = texelFetch(uPast, ivec3(to, 1), 0), l = texelFetch(uPast, ivec3(to, 0), 0); if (abs(one.w - far) > 0.04 + 0.02 * far || worthOf(l.a) < 1.0) continue;
        vec2 d = vec2(to) + 0.5 - uv * PAST; float w = exp(-4.0 * dot(d, d)); all += w; worth += w * worthOf(l.a); l.a = liveOf(l.a); light += w * l; skin += w * one; ra += w * texelFetch(uPast, ivec3(to, 2), 0); rb += w * texelFetch(uPast, ivec3(to, 3), 0);
    }
    if (all < 1e-3) return false;
    light /= all; light.a = valued(light.a, worth / all + 0.5); skin /= all; ra /= all; rb /= all; return true;
}
"""
#: ``carry_text``'s own lines, and what a street with cables has in their place: the small picture's places without the cables,
#: whose light is then the wall's behind them; and at the end the cables over it, each as much as it covers of the pixel.
_WITH_WIRES = (
    ("float cosOf(vec2 px)", _WIRE_GLSL.lstrip("\n") + "float cosOf(vec2 px)"),
    ("deep[4], near = 1e9,", "deep[4], parts = 0.0, near = 1e9,"),
    ("    for (int i = 0; i < 4; ++i) {      // the four nearest places of the small picture", """    bool close = false;      // whether a cable is anywhere near: nearly every pixel is spared the rest
    for (int i = 0; i < WIRES; ++i) { float on, off; vec3 along; if (wire(i, eye, v, 0.06, on, off, along) && off < HANGS[i].y + 5.0 * on / low.x / u_street_eye.w) close = true; }
    for (int i = 0; i < 4; ++i) {      // the four nearest places of the small picture"""),
    ("cosOf(((vec2(to) + 0.5) / low - 0.5) * whole) / lens;\n        float part",
     "cosOf(((vec2(to) + 0.5) / low - 0.5) * whole) / lens;\n        if (close && onWire(eye, viewRay(((vec2(to) + 0.5) / low - 0.5) * whole), is, 1.0 / low.x / u_street_eye.w)) { deep[i] = 1e9; continue; }\n        float part"),
    ("inverse += part / deep[i]; near", "inverse += part / deep[i]; parts += part; near"),
    ("    gEye = state(1); gAim = state(2);\n    bool plane", """    ivec2 mine = ivec2(floor(s)) + ivec2(own & 1, own >> 1);
    if (parts <= 0.0) {      // all four are cable: the nearest place round them that is none
        float best = 1e9; for (int y = -3; y <= 3; ++y) for (int x = -3; x <= 3; ++x) {
            ivec2 to = clamp(ivec2(round(s)) + ivec2(x, y), ivec2(0), ivec2(low) - 1); vec2 off = vec2(to) - s, place = ((vec2(to) + 0.5) / low - 0.5) * whole; float is = texelFetch(uSmall, ivec3(to, layer + 1), 0).w;
            if (dot(off, off) < best && !onWire(eye, viewRay(place), is, 1.0 / low.x / u_street_eye.w)) { best = dot(off, off); mine = to; deep[0] = is > 100.0 ? 1000.0 : is * cosOf(place) / lens; }
        }
        if (best > 1e8) deep[0] = 1000.0;
        own = 0; parts = 1.0; near = far = deep[0]; inverse = 1.0 / deep[0];
    }
    gEye = state(1); gAim = state(2);
    bool plane"""),
    ("plane ? 1.0 / inverse", "plane ? parts / inverse"),
    ("ivec2 to = clamp(ivec2(floor(s)) + ivec2(own & 1, own >> 1), ivec2(0), ivec2(low) - 1); vec4 mid", "ivec2 to = clamp(mine, ivec2(0), ivec2(low) - 1); vec4 mid"),
    ("    imageStore(uStreet, at, light); imageStore(uSkin", """    float foot = 1.0 / size.x / u_street_eye.w, behind = t;
    for (int i = 0; i < WIRES && close; ++i) {
        float on, off, all = 0.0; vec3 along; if (!wire(i, eye, v, 0.0, on, off, along) || on > behind) continue;
        float wide = foot * on * tallOf(i) * (1.0 + 2.3 * smoothstep(11.0, 22.0, on)), thick = HANGS[i].y + (0.0004 + 0.00025 * on) / 0.9;      // the lens is softer further off; and where the street's own rays call it met
        float cover = clamp((min(thick, off + 0.5 * wide) - max(-thick, off - 0.5 * wide)) / wide, 0.0, 1.0); if (cover <= 0.0) continue;
        vec4 l, k, a, b; bool lit = wirePast(eye + v * on, l, k, a, b);
        for (int n = 1; n <= 8 && !lit; ++n) { vec3 step_ = along * 0.06 * float(n * n); lit = wirePast(eye + v * on + step_, l, k, a, b) || wirePast(eye + v * on - step_, l, k, a, b); }      // something hid it from the copy: its next piece
        if (!lit) {      // the copy never saw it: as the small picture has it
            l = k = a = b = vec4(0.0);
            for (int y = -2; y <= 2; ++y) for (int x = -2; x <= 2; ++x) {
                ivec2 to = clamp(ivec2(round(s)) + ivec2(x, y), ivec2(0), ivec2(low) - 1); vec4 one = texelFetch(uSmall, ivec3(to, layer + 1), 0), q = texelFetch(uSmall, ivec3(to, layer), 0); if (abs(one.w - on) > 0.06 + 0.03 * on) continue;
                vec2 d = vec2(to) - s; float w = exp(-0.7 * dot(d, d)); q.a = liveOf(q.a); l += w * q; k += w * one; a += w * texelFetch(uSmall, ivec3(to, layer + 2), 0); b += w * texelFetch(uSmall, ivec3(to, layer + 3), 0); all += w;
            }
            if (all > 0.0) { l /= all; k /= all; a /= all; b /= all; } else { l = vec4(0.15 * light.rgb, liveOf(light.a)); k = skin; a = ra; b = rb; }
        }
        light.rgb = mix(light.rgb, l.rgb, cover); if (cover > 0.5) { light.a = l.a; t = on; skin = k; ra = a; rb = b; }
    }
    imageStore(uStreet, at, light); imageStore(uSkin"""),
)


def progress_text() -> str:
    """What this record does: a small picture or a band, and whether what is there is copied first."""
    copies = " || ".join(f"round_ == {n}" for n in COPIES)
    return VERSION + "layout(local_size_x = 1) in;\n" + BLOCK + "layout(rgba32f, binding = 1) uniform image2D uProgress;\n" + STATE_GLSL + f"""
void put(int k, vec4 v) {{ imageStore(uProgress, ivec2(k, 0), v); }}
void main() {{
    vec4 was = state(0), did = state(9); float view = u_street_plan.x + 1.0; bool same = was.x == view, first = did.z <= 0.0; vec2 size = u_street_size.xy;
    float count = same ? was.y + 1.0 : 0.0, settles = same ? was.z : first ? {FIRST}.0 : {SETTLES}.0;
    int rows = int(u_street_plan.y), bands = (int(size.y) + rows - 1) / rows, band = int(count - settles), round_ = band / bands; bool small = band < 0;
    if (small) {{
        vec4 last = state(4); put(6, state(3)); put(7, last); put(8, state(5)); put(3, u_street_eye); put(4, vec4(u_street_aim.xy, size.x / size.y, 1.0 - last.w));
        float groups = ceil(size.x / 8.0) * float(rows / 8), side = min(sqrt(groups * 64.0 / (size.x * size.y)), 1.0);      // as many groups as a band has, in the view's shape
        put(5, vec4(8.0 * clamp(floor(size * side / 8.0), vec2(1.0), vec2({SMALL[0] // 8}.0, {SMALL[1] // 8}.0)), 0.0, 0.0));
    }}
    bool copies = !small && band == round_ * bands && ({copies});
    if (copies) {{ put(1, u_street_eye); put(2, vec4(u_street_aim.xy, size.x / size.y, float(round_))); }}
    put(9, vec4(small ? 1.0 : 0.0, copies ? 1.0 : 0.0, did.z + (small ? 1.0 : 0.0), 0.0));
    put(0, vec4(view, count, settles, min(was.w + 1.0 / {FADES}.0, 1.0)));
}}
"""


def keep_text() -> str:
    """The full images, and the picture from under the road, into the copy."""
    return VERSION + LOCAL + BLOCK + f"""
layout(rgba16f, binding = 1) writeonly uniform image3D uPastKept;
layout(rgba16f, binding = 2) writeonly uniform image2D uPastMirrorKept;
layout(rgba32f, binding = 3) readonly uniform image2D uProgress;
layout(binding = 4) uniform sampler2D uStreetNow;
layout(binding = 5) uniform sampler2D uSkinNow;
layout(binding = 6) uniform sampler2D uReachANow;
layout(binding = 7) uniform sampler2D uReachBNow;
layout(binding = 8) uniform sampler2D uMirrorNow;
{STATE_GLSL}
void main() {{
    if (state(9).y < 0.5) return;
    ivec2 at = ivec2(gl_GlobalInvocationID.xy), whole = imageSize(uPastKept).xy, low = imageSize(uPastMirrorKept); vec2 size = u_street_size.xy, step_ = size / vec2(whole);
    if (all(lessThan(at, low))) imageStore(uPastMirrorKept, at, textureLod(uMirrorNow, (vec2(at) + 0.5) / vec2(low), 0.0));
    if (any(greaterThanEqual(at, whole))) return;
    ivec2 most = ivec2(size) - 1, mid = min(ivec2((vec2(at) + 0.5) * step_), most), from = ivec2(round(vec2(at) * step_)), many = clamp(ivec2(round(step_)), ivec2(1), ivec2(4));
    vec4 own = texelFetch(uSkinNow, mid, 0), light = texelFetch(uStreetNow, mid, 0), more, skin = own, ra = texelFetch(uReachANow, mid, 0), rb = texelFetch(uReachBNow, mid, 0); float all = 1.0, worth = worthOf(light.a); light.a = liveOf(light.a);
    for (int i = 0; i < 12; ++i) {{      // the lens has drawn the edge of a nearer thing into what lies behind it: no light to remember
        float round_ = 0.5236 * float(i); if (texelFetch(uSkinNow, clamp(mid + ivec2(round((i % 2 == 0 ? 0.0045 : 0.0022) * size.x * vec2(cos(round_), sin(round_)))), ivec2(0), most), 0).w < 0.7 * own.w - 0.5) worth = 0.0;
    }}
    for (int y = 0; y < many.y; ++y) for (int x = 0; x < many.x; ++x) {{      // a texel is the mean of the pixels it covers, of those on its own thing
        ivec2 to = min(from + ivec2(x, y), most); if (many == ivec2(1) || to == mid) continue; vec4 one = texelFetch(uSkinNow, to, 0); if (abs(one.w - own.w) > 0.02 * own.w) continue;
        more = texelFetch(uStreetNow, to, 0); more.a = liveOf(more.a); light += more; skin += one; ra += texelFetch(uReachANow, to, 0); rb += texelFetch(uReachBNow, to, 0); all += 1.0;
    }}
    light /= all; imageStore(uPastKept, ivec3(at, 0), vec4(light.rgb, valued(light.a, worth))); imageStore(uPastKept, ivec3(at, 1), vec4(skin.xyz / all, own.w)); imageStore(uPastKept, ivec3(at, 2), ra / all); imageStore(uPastKept, ivec3(at, 3), rb / all);
}}
"""


def carry_text(lamps: str, wires: tuple[tuple[str, str, str, str], ...] = ()) -> str:
    """The full images of a view that has just been drawn small: each pixel's distance from the small picture, its light
    from the copy where that shows the same place, and from the small picture where it does not. ``lamps``: the street's own
    and their glow, as its text has them. ``wires``: its cables (``concrete_alley.CABLES``)."""
    text = VERSION + LOCAL + BLOCK + VIEW_GLSL + """
layout(rgba16f, binding = 1) writeonly uniform image2D uStreet;
layout(rgba16f, binding = 2) writeonly uniform image2D uSkin;
layout(rgba16f, binding = 3) writeonly uniform image2D uReachA;
layout(rgba16f, binding = 4) writeonly uniform image2D uReachB;
layout(rgba32f, binding = 5) readonly uniform image2D uProgress;
layout(binding = 6) uniform sampler3D uPast;
layout(binding = 7) uniform sampler3D uSmall;
""" + STATE_GLSL + SEEN_GLSL + PAST_GLSL + f"const float PI = 3.14159265, WORTH = {WORTH}.0;\n" + HASH_GLSL + lamps + SHINES_GLSL + """
float cosOf(vec2 px) { return u_street_eye.w / length(vec3(px.x, px.y + tan(u_street_aim.y - viewTip()) * u_street_eye.w, u_street_eye.w)); }      // between a pixel's ray and the lens's axis
void main() {
    if (state(9).x < 0.5) return;
    ivec2 at = ivec2(gl_GlobalInvocationID.xy); vec2 size = u_street_size.xy; if (any(greaterThanEqual(at, ivec2(size)))) return;
    vec2 whole = vec2(1.0, size.y / size.x), uv = (vec2(at) + 0.5) / size, low = state(5).xy, s = uv * low - 0.5, f = fract(s); int layer = 4 * int(state(4).w + 0.5), own = 0;
    vec3 eye = u_street_eye.xyz, v = viewRay((uv - 0.5) * whole); float lens = cosOf((uv - 0.5) * whole), deep[4], near = 1e9, far = 0.0, inverse = 0.0, heavy = -1.0;
    for (int i = 0; i < 4; ++i) {      // the four nearest places of the small picture: how far this pixel's ray goes to lie as deep as each
        ivec2 to = clamp(ivec2(floor(s)) + ivec2(i & 1, i >> 1), ivec2(0), ivec2(low) - 1); float is = texelFetch(uSmall, ivec3(to, layer + 1), 0).w;
        deep[i] = is > 100.0 ? 1000.0 : is * cosOf(((vec2(to) + 0.5) / low - 0.5) * whole) / lens;
        float part = ((i & 1) == 0 ? 1.0 - f.x : f.x) * ((i >> 1) == 0 ? 1.0 - f.y : f.y); inverse += part / deep[i]; near = min(near, deep[i]); far = max(far, deep[i]); if (part > heavy) { heavy = part; own = i; }
    }
    gEye = state(1); gAim = state(2);
    bool plane = far < 1.3 * near; float t = plane ? 1.0 / inverse : deep[own]; bool known = plane && inPast(eye + v * t) > 0.3;      // one over the depth is straight across any plane
    if (!known) {      // an edge: the nearest of them that the copy shows there
        float best = 1e9; for (int i = 0; i < 4; ++i) if (deep[i] < best && inPast(eye + v * deep[i]) > 0.3) best = deep[i];
        if (best < 1e8) { t = best; known = true; }
    }
    vec4 light, skin, ra, rb;
    if (known && remembered(eye + v * t, light, skin, ra, rb)) light.a = valued(liveOf(light.a), min(worthOf(light.a), 2.0 * WORTH - 1.0));      // it will take new samples as if it had no more
    else {
        ivec2 to = clamp(ivec2(floor(s)) + ivec2(own & 1, own >> 1), ivec2(0), ivec2(low) - 1); vec4 mid = texelFetch(uSmall, ivec3(to, layer + 1), 0); light = skin = ra = rb = vec4(0.0); float all = 0.0;
        for (int y = -1; y <= 1; ++y) for (int x = -1; x <= 1; ++x) {
            ivec2 by = clamp(to + ivec2(x, y), ivec2(0), ivec2(low) - 1); vec4 one = texelFetch(uSmall, ivec3(by, layer + 1), 0), l = texelFetch(uSmall, ivec3(by, layer), 0); vec2 off = vec2(by) - s;
            float w = exp(-0.9 * dot(off, off)) * max(1.0 - 12.0 * abs(one.w - mid.w) / mid.w, 0.0) + 1e-5; w *= max(1.0 - 4.0 * length(one.xy - mid.xy), 0.02);
            l.a = liveOf(l.a); light += w * l; skin += w * one; ra += w * texelFetch(uSmall, ivec3(by, layer + 2), 0); rb += w * texelFetch(uSmall, ivec3(by, layer + 3), 0); all += w;
        }
        light /= all; skin /= all; ra /= all; rb /= all;
        if (light.a > 0.0) {      // wet ground is all grain, and a smooth one shines in blots: each crumb has the skin of one of the places round it, by lot, and keeps it from picture to picture
            float foot = t / size.x / u_street_eye.w, crumb = max(0.006, exp2(ceil(log2(foot)))); vec3 lot = h3(ivec3(ivec2(floor((eye + v * t).xz / crumb)), 31));
            vec4 one = texelFetch(uSmall, ivec3(clamp(ivec2(floor(s + lot.xy * 3.0 - 1.0)), ivec2(0), ivec2(low) - 1), layer + 1), 0); if (abs(one.w - mid.w) < 0.12 * mid.w && distance(one.xy, mid.xy) < 0.5) skin = one;      // of the same face: the house behind the far pavement is as near
        }
    }
    imageStore(uStreet, at, light); imageStore(uSkin, at, vec4(skin.xyz, min(t, 120.0))); imageStore(uReachA, at, ra); imageStore(uReachB, at, rb);
}
"""
    if not wires:
        return text
    starts, ends, hangs = (", ".join(one) for one in ([w[0] for w in wires], [w[1] for w in wires], [f"vec2({w[2]}, {w[3]})" for w in wires]))
    n = len(wires)
    # a cable's distance in the street is divided by the length of a step along x (``concrete_alley``'s ``cable``): so it is that much taller than thick
    text = text.replace("float cosOf(vec2 px)", f"""const int WIRES = {n}; const vec3 FROM[{n}] = vec3[{n}]({starts}), TILL[{n}] = vec3[{n}]({ends}); const vec2 HANGS[{n}] = vec2[{n}]({hangs});
float tallOf(int i) {{ vec3 way = TILL[i] - FROM[i]; return abs(way.x) / length(way); }}
float cosOf(vec2 px)""")
    for line, instead in _WITH_WIRES:
        if text.count(line) != 1:
            raise ValueError(f"carry_text has changed under its cables: {line[:60]!r}")
        text = text.replace(line, instead)
    return text


def carry_mirror_text() -> str:
    """The picture from under the road for the new view, by the distances of its small one: from the copy's where that shows
    the same thing, else the small one's own; and always that where the road shows itself, far off and flat: such a place
    mirrors on, another thing to each eye."""
    return VERSION + LOCAL + BLOCK + VIEW_GLSL + """
layout(rgba16f, binding = 1) writeonly uniform image2D uMirror;
layout(rgba32f, binding = 2) readonly uniform image2D uProgress;
layout(binding = 3) uniform sampler2D uPastMirror;
layout(binding = 4) uniform sampler3D uSmall;
""" + STATE_GLSL + SEEN_GLSL + PAST_MIRROR_GLSL + """
void main() {
    if (state(9).x < 0.5) return;
    ivec2 at = ivec2(gl_GlobalInvocationID.xy), size = imageSize(uMirror); if (any(greaterThanEqual(at, size))) return;
    vec2 whole = vec2(1.0, float(size.y) / float(size.x)), uv = (vec2(at) + 0.5) / vec2(size), low = lowOf(state(5).xy), s = uv * low - 0.5; int layer = 8 + int(state(4).w + 0.5);
    vec3 v = viewRay((uv - 0.5) * whole * WIDER), eye = u_street_eye.xyz, old; float start = fromOf(-v, eye.y); ivec2 mid = ivec2(round(s));      // the world upside down, seen from the eye itself
    vec4 light = vec4(0.0); float all = 0.0, own = texelFetch(uSmall, ivec3(clamp(mid, ivec2(0), ivec2(low) - 1), layer), 0).a;
    for (int y = -1; y <= 1; ++y) for (int x = -1; x <= 1; ++x) {
        vec4 one = texelFetch(uSmall, ivec3(clamp(mid + ivec2(x, y), ivec2(0), ivec2(low) - 1), layer), 0); vec2 off = vec2(mid + ivec2(x, y)) - s;
        float w = exp(-1.2 * dot(off, off)) * (abs(one.a - own) < 0.25 * (own + start) ? 1.0 : 0.05); light += w * one; all += w;
    }
    light /= all; float held = pastMirror((eye + v * (start + min(light.a, 100.0))) * vec3(1.0, -1.0, 1.0), old);
    imageStore(uMirror, at, vec4(mix(light.rgb, old, held), light.a));
}
"""


__all__ = ["COPIES", "FADES", "FIRST", "LATE", "PAST", "PAST_GLSL", "PAST_MIRROR", "PAST_MIRROR_GLSL", "ROW", "SEEN_GLSL", "SETTLES", "SHINES_GLSL", "SMALL", "STATE_GLSL", "WORTH", "carry_mirror_text", "carry_text",
           "keep_text", "progress_text"]
