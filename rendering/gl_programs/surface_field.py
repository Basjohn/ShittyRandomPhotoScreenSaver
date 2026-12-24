"""The compute text of the struck water (N6.1; ``core/surface_field.py`` holds its arithmetic and its numbers). A mode
builds the two entries over its own ``float fieldWater(vec2 xz)``: how much of a place is water, 0 land to 1.

``strike_text``: which steps are due and the strikes each begins, into the kept ring a mode also draws its crowns from
(its trigger the record's step count), and which of them are large and still young. ``step_text``: one
substep of every cell, from one image into the other (its height, its velocity, how much of it is water); the first of a
step's two puts its strikes in. ``shape_text``: what is drawn, once a frame: height, slope along x and z and how hard the
water is bent, in an image read as smoothly as any other."""
from __future__ import annotations

from core.surface_field import (
    ECHOES, HITS, HIT_DEPTH, HIT_WIDTH, KEPT_STEPS, LEVELS, ROUND_STEPS, SLOTS, STANDING, STANDING_SIZE, STEPS_PER_SECOND, STRIKES, SUBSTEP)

FIELD_BLOCK_GLSL = f"""
const int FIELD_HITS = {HITS};
// Grid: cells across x and z, a cell's width, the outer edge's cells. Wave: how much of its spread a cell's velocity gains a
// substep, and of that spread's own; damping, smoothing. Seed (x). Rain: the grid's middle (world x and z), strikes a
// second, how deep the deepest dents. Hits: strikes that were asked for, not rolled (world x and z, how strong; 0 none).
"""
_FIELD_MEMBERS = "vec4 u_field_grid; vec4 u_field_wave; vec4 u_field_seed; vec4 u_field_rain; vec4 u_field_hits[FIELD_HITS];"
STRIKE_GLSL = """
// One strike: where (world x and z), how wide, how deep; the step it began at (its last twenty bits), its own number for anything drawn of it,
// its size (0 .. 1, a hit's past 1), how much of its place is water.
struct FieldStrike { vec4 place; vec4 birth; };
"""
STRUCK_GLSL = f"""
const int FIELD_SLOTS = {SLOTS}, FIELD_STRIKES = {STRIKES}, FIELD_KEPT = {KEPT_STEPS}, FIELD_ROUND = {ROUND_STEPS};
const float FIELD_SUBSTEP = {SUBSTEP!r}, FIELD_STEPS = {float(STEPS_PER_SECOND)!r}, FIELD_LEVELS = {LEVELS!r};
const int FIELD_STANDING = {STANDING}, FIELD_ECHOES = {len(ECHOES)};
const int FIELD_ECHO[{len(ECHOES)}] = int[{len(ECHOES)}]({", ".join(str(back) for back, _share in ECHOES)});
const float FIELD_ECHOED[{len(ECHOES)}] = float[{len(ECHOES)}]({", ".join(repr(share) for _back, share in ECHOES)});
const float FIELD_STANDING_SIZE = {STANDING_SIZE!r}, FIELD_HIT_WIDTH = {HIT_WIDTH!r}, FIELD_HIT_DEPTH = {HIT_DEPTH!r};
""" + STRIKE_GLSL + """
uint fieldHash(uint seed, uint step_, uint n, uint which) {
    uint h = 2166136261u;
    uint parts[4] = uint[4](seed, step_, n, which);
    for (int i = 0; i < 4; ++i) { h = (h ^ parts[i]) * 1597334673u; h ^= h >> 15; }
    h *= 2246822519u;
    return h ^ (h >> 13);
}
float fieldUnit(uint seed, uint step_, uint n, uint which) { return float(fieldHash(seed, step_, n, which) >> 8) / 16777215.0; }
vec2 fieldPlace(ivec2 cell) { return u_field_rain.xy + (vec2(cell) + 0.5 - 0.5 * u_field_grid.xy) * u_field_grid.z; }
"""


def _head(water: str, local: str, block: str) -> str:
    return "#version 440\n" + local + "\n" + FIELD_BLOCK_GLSL + block + STRUCK_GLSL + water


def block(members: str = "", binding: int = 18) -> str:
    """The entries' uniform block, with a mode's own ``members`` its ``fieldWater`` reads."""
    return (f"layout(std140, binding = {binding}) uniform SurfaceField {{ uvec4 u_srpss_compute; {_FIELD_MEMBERS} "
            f"{members} }};\n")


#: The strikes kept, which steps this record makes (the oldest due, the newest), and the large young ones (their places in
#: ``struck``, -1 none), newest first.
STRIKES_BUFFER_GLSL = f"""layout(std430, binding = 5) %s buffer FieldStrikes {{
    ivec4 due; int standing[{STANDING}]; FieldStrike struck[];
}};
"""
_STRIKES = STRIKES_BUFFER_GLSL
#: The buffer's bytes.
STRIKE_BYTES = 16+4*STANDING+32*STRIKES*KEPT_STEPS


def strike_text(water: str, members: str = "") -> str:
    """The entry that says which steps are due and begins their strikes (one group, before every slot). A hit stays in the
    records a while, so none is lost between two frames; it is put in once, by its place, at the newest step."""
    return _head(water, "layout(local_size_x = 1) in;", block(members)) + _STRIKES % "" + """
void main() {
    int now = int(u_srpss_compute.x), since = now - int(u_srpss_compute.y);
    if (since < 0) since += FIELD_ROUND;                             // the count began again
    // New storage, or a clock that went back: as after a gap.
    if (u_srpss_compute.z != 0u || since >= FIELD_ROUND / 2) since = FIELD_KEPT;
    int first = max(now - min(since, FIELD_SLOTS) + 1, 0);
    // Steps that were left out struck nothing: what stands in their places is two seconds old.
    for (int i = (now - min(since, FIELD_KEPT) + 1 + FIELD_KEPT) * FIELD_STRIKES; i < (first + FIELD_KEPT) * FIELD_STRIKES; ++i)
        struck[i % (FIELD_KEPT * FIELD_STRIKES)] = FieldStrike(vec4(0.0), vec4(-1.0, 0.0, 0.0, 0.0));
    due = ivec4(first, now, 0, 0);
    uint seed = uint(u_field_seed.x);
    for (int made = first; made <= now; ++made) for (uint n = 0u; n < uint(FIELD_STRIKES); ++n) {
        uint step_ = uint(made % FIELD_ROUND);
        FieldStrike one = FieldStrike(vec4(0.0), vec4(-1.0, 0.0, 0.0, 0.0));
        if (fieldUnit(seed, step_, n, 0u) < u_field_rain.z / (FIELD_STEPS * float(FIELD_STRIKES))) {
            vec2 across = (vec2(fieldUnit(seed, step_, n, 1u), fieldUnit(seed, step_, n, 2u)) - 0.5)
                        * (u_field_grid.xy - 2.0 * u_field_grid.w) * u_field_grid.z;
            float size = fieldUnit(seed, step_, n, 3u);
            size *= size * size;                                     // many small ones, few large
            one.place = vec4(u_field_rain.xy + across, u_field_grid.z * (1.8 + 3.2 * size), u_field_rain.w * (0.2 + 0.8 * size));
            one.birth = vec4(float(step_ & 0xFFFFFu), fieldUnit(seed, step_, n, 4u), size, fieldWater(one.place.xy));
        }
        struck[(step_ % uint(FIELD_KEPT)) * uint(FIELD_STRIKES) + n] = one;
    }
    for (int h = 0; h < FIELD_HITS; ++h) {
        vec4 hit = u_field_hits[h];
        bool fresh = hit.z > 0.0;
        for (int back = 0; fresh && back < FIELD_HITS * FIELD_KEPT / 4; ++back)
            fresh = struck[((now + FIELD_KEPT - back / FIELD_HITS) % FIELD_KEPT) * FIELD_STRIKES + FIELD_STRIKES - 1 - back % FIELD_HITS].place.xy != hit.xy;
        if (!fresh) continue;
        struck[(now % FIELD_KEPT) * FIELD_STRIKES + FIELD_STRIKES - 1 - h] = FieldStrike(
            vec4(hit.xy, u_field_grid.z * FIELD_HIT_WIDTH * (0.7 + 0.3 * hit.z), u_field_rain.w * FIELD_HIT_DEPTH * hit.z),
            vec4(float(now & 0xFFFFF), fract(dot(hit.xy, vec2(127.1, 311.7))), 1.0 + hit.z, fieldWater(hit.xy)));
    }
    int many = 0;
    for (int back = 0; back < FIELD_KEPT && many < FIELD_STANDING; ++back) for (int n = 0; n < FIELD_STRIKES; ++n) {
        int at = ((now + FIELD_KEPT - back) % FIELD_KEPT) * FIELD_STRIKES + n;
        if (many < FIELD_STANDING && struck[at].birth.z >= FIELD_STANDING_SIZE && struck[at].birth.w > 0.5) standing[many++] = at;
    }
    for (; many < FIELD_STANDING; ++many) standing[many] = -1;
}
"""


def step_text(water: str, slot: int | None = None, members: str = "") -> str:
    """The entry that makes one substep (``over`` the image it writes): a slot's first, which puts its step's strikes in, or
    (no ``slot``) the second of any."""
    first = "" if slot is None else f"\n#define FIELD_SLOT {slot}"
    return _head(water, "layout(local_size_x = 8, local_size_y = 8) in;" + first, block(members)) + """
layout(rgba32f, binding = 6) readonly uniform image2D uFieldWas;
layout(rgba32f, binding = 7) writeonly uniform image2D uFieldNow;
#ifdef FIELD_SLOT
""" + _STRIKES % "readonly" + """// Slots run last to first; those that run take the due steps in turn, so the oldest is always made first.
int fieldStep() {
    int step_ = due.x;
    for (int slot = FIELD_SLOTS - 1; slot > FIELD_SLOT; --slot)
        if (FIELD_SLOTS * ((due.y + slot) / FIELD_SLOTS) - slot >= due.x) ++step_;
    return step_;
}
#endif
// The strikes on a place, each a dent with its water raised round it: they add none.
float fieldDent(vec2 at) {
    float dent = 0.0;
#ifdef FIELD_SLOT
    int step_ = fieldStep();
    for (int e = 0; e < FIELD_ECHOES; ++e) {
        int began = step_ - FIELD_ECHO[e], first = ((began + FIELD_KEPT) % FIELD_KEPT) * FIELD_STRIKES;
        for (int n = 0; n < FIELD_STRIKES; ++n) {
            vec4 one = struck[first + n].place;
            if (one.w <= 0.0 || struck[first + n].birth.x != float(began & 0xFFFFF)) continue;   // none, or one of a lap ago
            vec2 off = (at - one.xy) / one.z;
            float away = dot(off, off);
            if (away < 30.0) dent += FIELD_ECHOED[e] * one.w * (1.0 - away) * exp(-away);
        }
    }
#endif
    return dent;
}
const float FIELD_WEIGHT[3] = float[3](0.0, 4.0 / 6.0, 1.0 / 6.0);   // itself, a side, a corner
// The group's cells with two round them, read once for all of it, and what each (with one round them) gains in height.
const int TILE = 12, GAINS = 10;
shared vec3 tile[TILE * TILE];
shared float gains[GAINS * GAINS];
vec2 fieldSpread(int at) {
    vec3 own = tile[at];
    vec2 gained = vec2(0.0);
    for (int z = -1; z <= 1; ++z) for (int x = -1; x <= 1; ++x) {
        vec3 there = tile[at + TILE * z + x];
        gained += FIELD_WEIGHT[abs(x) + abs(z)] * min(own.z, there.z) * (there.xy - own.xy);
    }
    return gained;
}
void main() {
    ivec2 cell = ivec2(gl_GlobalInvocationID.xy), size = ivec2(u_field_grid.xy), own = ivec2(gl_LocalInvocationID.xy);
    ivec2 corner = 8 * ivec2(gl_WorkGroupID.xy) - 2;
    // Past the edge stands the edge's own cell: no difference, so nothing goes there.
    for (int i = int(gl_LocalInvocationIndex); i < TILE * TILE; i += 64)
        tile[i] = imageLoad(uFieldWas, clamp(corner + ivec2(i % TILE, i / TILE), ivec2(0), size - 1)).xyz;
    barrier();
    for (int i = int(gl_LocalInvocationIndex); i < GAINS * GAINS; i += 64) {
        ivec2 at = clamp(corner + 1 + ivec2(i % GAINS, i / GAINS), ivec2(0), size - 1) - corner;
        gains[i] = all(lessThan(at, ivec2(TILE - 1))) ? fieldSpread(at.x + TILE * at.y).x : 0.0;
    }
    barrier();
    if (any(greaterThanEqual(cell, size))) return;
    vec3 here = tile[own.x + 2 + TILE * (own.y + 2)];
    float water = fieldWater(fieldPlace(cell));
    if (water <= 0.0) { imageStore(uFieldNow, cell, vec4(0.0)); return; }
    vec2 once = fieldSpread(own.x + 2 + TILE * (own.y + 2));
    float twice = 0.0;
    for (int z = -1; z <= 1; ++z) for (int x = -1; x <= 1; ++x) {
        if (x == 0 && z == 0) continue;
        twice += FIELD_WEIGHT[abs(x) + abs(z)] * min(here.z, tile[own.x + 2 + x + TILE * (own.y + 2 + z)].z)
               * (gains[own.x + 1 + x + GAINS * (own.y + 1 + z)] - once.x);
    }
    float inside = float(min(min(cell.x, size.x - 1 - cell.x), min(cell.y, size.y - 1 - cell.y)));
    float swallowed = clamp(1.0 - (inside + 0.5) / u_field_grid.w, 0.0, 1.0);
    float kept = exp(-FIELD_SUBSTEP * (u_field_wave.z + 30.0 * swallowed * swallowed));
    float velocity = (here.y + u_field_wave.x * once.x - u_field_wave.y * twice - FIELD_SUBSTEP * FIELD_LEVELS * here.x
                      + u_field_wave.w * once.y) * kept;
    imageStore(uFieldNow, cell, vec4(here.x + FIELD_SUBSTEP * velocity - water * fieldDent(fieldPlace(cell)), velocity, water, 0.0));
}
"""


def shape_text(members: str = "") -> str:
    """The entry that makes the drawn picture of the field (``over`` it), each cell's slope from both its sides."""
    return _head("", "layout(local_size_x = 8, local_size_y = 8) in;", block(members)) + """
layout(rgba32f, binding = 6) readonly uniform image2D uFieldWas;
layout(rgba16f, binding = 7) writeonly uniform image2D uFieldShape;
void main() {
    ivec2 cell = ivec2(gl_GlobalInvocationID.xy), size = ivec2(u_field_grid.xy);
    if (any(greaterThanEqual(cell, size))) return;
    vec3 here = imageLoad(uFieldWas, cell).xyz;
    vec2 slope = vec2(0.0);
    float bent = 0.0;
    for (int z = -1; z <= 1; ++z) for (int x = -1; x <= 1; ++x) {
        vec3 there = imageLoad(uFieldWas, clamp(cell + ivec2(x, z), ivec2(0), size - 1)).xyz;
        float rise = min(here.z, there.z) * (there.x - here.x);
        slope += (x == 0 || z == 0 ? 4.0 : 1.0) / 12.0 * rise * vec2(x, z);
        bent += (x == 0 || z == 0 ? 4.0 : 1.0) / 6.0 * rise;
    }
    imageStore(uFieldShape, cell, vec4(here.x, slope / u_field_grid.z, bent / (u_field_grid.z * u_field_grid.z)));
}
"""


def field_values(field, rate: float, strength: float) -> dict:
    """The block's members for a ``core.surface_field.SurfaceField`` in this much rain."""
    return {"u_field_grid": [*map(float, field.cells), field.cell, field.edge],
            "u_field_wave": [field.runs, field.draws, field.damping, field.smoothing],
            "u_field_seed": [float(field.seed), 0.0, 0.0, 0.0], "u_field_rain": [*field.middle, float(rate), float(strength)],
            "u_field_hits": [0.0] * 4 * HITS}


#: The record's u32 fields: the steps made so far, then a slot's own count (``core.surface_field.slot_counts``).
STEPS_FIELD, SLOT_FIELDS = "field_steps", tuple(f"field_slot_{slot}" for slot in range(SLOTS))


def field_storage(field) -> tuple[tuple, tuple]:
    """The program's (buffers, images) for ``field``: its strikes; two states and the drawn shape."""
    from rendering.native.mode import StorageBuffer, StorageImage

    return ((StorageBuffer("field_strikes", STRIKE_BYTES),),
            (StorageImage("field_a", field.cells, "rgba32f"), StorageImage("field_b", field.cells, "rgba32f"),
             StorageImage("field_shape", field.cells, "rgba16f")))


def field_entries(strike: bytes, firsts, second: bytes, shape: bytes, samplers: tuple = ()) -> tuple:
    """The compute entries in order, from their packs: the strikes, each slot's two substeps (last slot first, the state
    ending where it began), the drawn shape. What no step is due for does not run. ``samplers``: what ``fieldWater``
    reads."""
    from rendering.native.mode import ComputeBinding, ComputePass

    def bound(image: str, resource: str, access: str):
        return ComputeBinding(image, resource, "image", access)

    entries = [ComputePass("field_strike", strike, groups=(1, 1, 1), trigger=STEPS_FIELD, samplers=samplers,
                           bindings=(ComputeBinding("FieldStrikes", "field_strikes", access="read_write"),))]
    for slot in reversed(range(SLOTS)):
        trigger = SLOT_FIELDS[slot]
        entries += [
            ComputePass(f"field_first_{slot}", firsts[slot], over="field_b", trigger=trigger, samplers=samplers,
                        bindings=(ComputeBinding("FieldStrikes", "field_strikes"), bound("uFieldWas", "field_a", "read"),
                                  bound("uFieldNow", "field_b", "write"))),
            ComputePass(f"field_second_{slot}", second, over="field_a", trigger=trigger, samplers=samplers,
                        bindings=(bound("uFieldWas", "field_b", "read"), bound("uFieldNow", "field_a", "write")))]
    entries.append(ComputePass("field_shape", shape, over="field_shape", trigger=STEPS_FIELD,
                               bindings=(bound("uFieldWas", "field_a", "read"), bound("uFieldShape", "field_shape", "write"))))
    return tuple(entries)


__all__ = ["FIELD_BLOCK_GLSL", "SLOT_FIELDS", "STEPS_FIELD", "STRIKES_BUFFER_GLSL", "STRIKE_BYTES", "STRIKE_GLSL", "STRUCK_GLSL", "block", "field_entries", "field_storage", "field_values", "shape_text", "step_text", "strike_text"]
