"""N5.5 box 1 (ABI 48): the 32-bit float item texture (Neon Lake's heightfield, N4.e's primitive), an optional round of
``mesh_buffer_check.py`` (``--rounds float_textures``; its child per API, the reference child for the Python side).

What it proves, on both backends in a hidden host, sizes 2 to 257 including odd, RGBA32F (the two-channel field: height
and bank distance, b 0 and a 1 as Python's GL_RG upload leaves them) and R32F (the one-channel one):

- ``exact``: every texel of both channels read with ``texelFetch`` in the fragment stage equal to Python's float32 bits,
  rows as Python's (memory row y is texel row y: ``texelFetch(t)`` reads ``data[t.y][t.x]`` on every backend); each
  readback pixel names the texel it read (``where``), so the check never depends on a backend's row order.
- ``vertex``: the same reads in the vertex stage (QRhi has no feature flag for vertex sampling): a quad a texel whose flat
  varyings carry ``texelFetch`` and ``sceneHeightfield``'s ``textureLod`` (the product's own text) to the pixel.
- ``filter``: ``sceneHeightfield`` and ``sceneHeightfieldBankDistance`` (linear, clamp) on an off-centre 256 x 256
  lattice: the water classification (an authored height of exactly 0) and the bank threshold (``>= 1 / (size - 1)``,
  Neon Lake's ``curved``) against Python's renderer (rule (a), the reference child drawing the same text over the
  product's ``HeightfieldTexture``) and Vulkan against native OpenGL (rule (b)); the values by their own ulp.
- replacement at the same size and at another size with ``texture_jobs.builds`` unchanged (a rebind, never a build);
  nothing uploaded at rest; the byte counts at 257 x 257 (1 056 784 and 264 196 bytes); the overlay released once the
  grid no longer grows; the linear gate (``compute_control`` ``no_float32_linear``) refusing a linear read with its
  reason and recovering; zero textures and bytes after teardown.

Negative controls: a flipped row order and RGBA16F storage leave ``exact`` (and are counted on the classification);
the overlay left bound after the grid shrinks keeps its bytes; the faked device refuses where the real one draws.

No CLI of its own, no visible window, no timing figures.
"""
from __future__ import annotations

import ctypes
import json
import struct
import time
from pathlib import Path

SIZES = (2, 3, 5, 17, 64, 129, 256, 257)
FORMATS = ("rgba32f", "r32f")
CONTROL_SIZES = (17, 257)
LATTICE = 256                      # the filter target's side (the off-centre lattice)
OFFSET = (0.3183, 0.6180)          # the lattice's offset in its own texels: almost every point between grid centres
REPLACE_SIZE, RESIZED = 129, 65
CARD = (260, 260)
MODE_CODE = 251                    # a harness code (uniform_vector_check's 250 beside it)
REST_RECORDS = 8
SETTLE_S = 10.0
WHERE_STRIDE = 512                 # where = 1 + x + y * 512 (0: no texel drew this pixel)
# Rule (a)/(b) on the filtered values: the classification exact, the values within this many float32 ulp. Measured
# 29 Nov 2026 (ABI 48 module from 69baa2d5, this machine's NVIDIA driver, validation on): the worst over both formats,
# every size, height and bank, the vertex stage's read against the fragment's, Python's GL against the core's GL
# (rule a) and Vulkan against GL (rule b) was 0 ulp; the hardware sampler is one path under every route, so the
# bound is the measured worst times 1.5: exact (evidence native_core/n3_2/20261129_n55_float_textures).
FILTER_ULP_BOUND = 0
TARGETS = {"fetch": ("red", "green", "lod", "where"), "vertex": ("red", "green", "lod", "where"),
           "filter": ("height", "bank", "where")}

_BLOCK = """layout(std140, binding = 18) uniform FloatProbe {
    vec4 u_probe;     // the grid's side, the lattice's divisor, 0, 0 (settings)
    float u_tick;     // the record's step (a new record each frame; read as 0)
};
// u_vertices (6 a texel) is the record's draw count only: one owner a name, never also a block member.
"""
_HEADER = """#version 440
#ifdef VULKAN
#define srpssVertexIndex gl_VertexIndex
#else
#define srpssVertexIndex gl_VertexID
#endif
"""


def _heightfield_glsl() -> str:
    from rendering.gl_programs.heightfield_glsl import HEIGHTFIELD_GLSL

    return HEIGHTFIELD_GLSL


def _where() -> str:
    return "float(1 + t.x + t.y * %d) + u_tick * 0.0" % WHERE_STRIDE


def shader_texts() -> dict[str, str]:
    """The round's shaders, one text for the core's bake and the Python reference (the product's heightfield text)."""
    field = _heightfield_glsl()
    fetch = "#version 440\n" + _BLOCK + """layout(binding = 1) uniform sampler2D uField;
#ifdef OVERLAY
layout(binding = 2) uniform sampler2D uOverlay;
#endif
layout(location = 0) in vec2 v_uv;
layout(location = 0) out float red;
layout(location = 1) out float green;
layout(location = 2) out float lod;
layout(location = 3) out float where;
""" + field + """
void main()
{
    ivec2 t = ivec2(gl_FragCoord.xy);
    int size = int(u_probe.x);
    vec4 texel = texelFetch(uField, t, 0);
#ifdef OVERLAY
    texel.r = max(texel.r, texelFetch(uOverlay, t, 0).r);   // the overlay is zeros: the grown build's read, unchanged
#endif
    red = texel.r;
    green = texel.g;
    lod = sceneHeightfield(uField, size, vec2(t) / float(size - 1));
    where = """ + _where() + """;
}
"""
    vertex_vert = _HEADER + _BLOCK + """layout(binding = 1) uniform sampler2D uField;
layout(location = 0) flat out vec4 vRead;
""" + field + """
void main()
{
    int size = int(u_probe.x);
    int index = srpssVertexIndex / 6;
    int corner = srpssVertexIndex - index * 6;
    ivec2 t = ivec2(index % size, index / size);
    vec4 texel = texelFetch(uField, t, 0);
    vRead = vec4(texel.r, texel.g, sceneHeightfield(uField, size, vec2(t) / float(size - 1)), """ + _where() + """);
    vec2 corners[6] = vec2[6](vec2(0.0, 0.0), vec2(1.0, 0.0), vec2(0.0, 1.0), vec2(1.0, 0.0), vec2(1.0, 1.0),
                              vec2(0.0, 1.0));
    vec2 p = (vec2(t) + corners[corner]) / float(size);
    gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}
"""
    vertex_frag = "#version 440\n" + """layout(location = 0) flat in vec4 vRead;
layout(location = 0) out float red;
layout(location = 1) out float green;
layout(location = 2) out float lod;
layout(location = 3) out float where;
void main()
{
    red = vRead.x;
    green = vRead.y;
    lod = vRead.z;
    where = vRead.w;
}
"""
    filt = "#version 440\n" + _BLOCK + """layout(binding = 1) uniform sampler2D uField;
layout(location = 0) in vec2 v_uv;
layout(location = 0) out float height;
layout(location = 1) out float bank;
layout(location = 2) out float where;
""" + field + """
void main()
{
    ivec2 t = ivec2(gl_FragCoord.xy);
    int size = int(u_probe.x);
    vec2 uv = (vec2(t) + vec2(%r, %r)) / u_probe.y;
    height = sceneHeightfield(uField, size, uv);
    bank = sceneHeightfieldBankDistance(uField, size, uv);
    where = """ % OFFSET + _where() + """;
}
"""
    overlay = fetch.replace("#version 440\n", "#version 440\n#define OVERLAY\n", 1)
    return {"float_fetch.frag": fetch, "float_fetch_overlay.frag": overlay, "float_vertex.vert": vertex_vert,
            "float_vertex.frag": vertex_frag, "float_filter.frag": filt}


def bake(folder: Path) -> dict[str, bytes]:
    import probe_rings

    return {name: probe_rings.bake(text, name, folder) for name, text in shader_texts().items()}


# --------------------------------------------------------------------------------------------------- the data

def canonical(size: int, scale: float = 1.0) -> dict:
    """Neon Lake's editable basin at ``size`` (the product's ``basin_profile``), heights that are not float32 normals
    made 0 as ``normalize_heightfield`` admits them (a denormal is never an authored height)."""
    from rendering.gl_programs.heightfield import basin_profile

    record = basin_profile(size)
    heights = []
    for h in record["heights"]:
        h = float(h) * scale
        heights.append(0.0 if h < 2.0 ** -126 else min(1.0, h))
    return {"version": 1, "size": size, "heights": heights}


def python_bytes(record: dict, fmt: str) -> bytes:
    """What Python's HeightfieldTexture uploads: RG32F pairs (two components) or R32F (one)."""
    from rendering.gl_programs.heightfield import heightfield_bytes, heightfield_surface_bytes

    return heightfield_surface_bytes(record) if fmt == "rgba32f" else heightfield_bytes(record)


def expected(record: dict, fmt: str):
    """(size, size, 2) float32: what texelFetch's r and g read (R32F samples as (r, 0, 0, 1))."""
    import numpy as np

    size = int(record["size"])
    data = np.frombuffer(python_bytes(record, fmt), "<f4")
    if fmt == "rgba32f":
        return data.reshape(size, size, 2).copy()
    out = np.zeros((size, size, 2), np.float32)
    out[..., 0] = data.reshape(size, size)
    return out


def core_pixels(record: dict, fmt: str, *, flip: bool = False, half: bool = False) -> tuple[bytes, str]:
    """The core's upload of the same field: RGBA32F texels (b 0, a 1: Python's GL_RG upload) or R32F, rows top first
    as given. ``flip`` (control): the rows reversed. ``half`` (control): RGBA16F storage of the same texels."""
    import numpy as np

    rg = expected(record, fmt)
    if flip:
        rg = rg[::-1].copy()
    if fmt == "r32f" and not half:
        return np.ascontiguousarray(rg[..., 0]).astype("<f4").tobytes(), "r32f"
    rgba = np.zeros(rg.shape[:2] + (4,), np.float32)
    rgba[..., :2] = rg
    rgba[..., 3] = 1.0
    if half:
        return rgba.astype("<f2").tobytes(), "rgba16f"
    return rgba.astype("<f4").tobytes(), "rgba32f"


def frames_path(out, name: str) -> Path:
    """A renderer's frames in the harness's work folder (deleted once judged)."""
    folder = Path(out) / "work"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"float_textures_{name}.npz"


def texture_bytes(size: int, fmt: str) -> int:
    return size * size * {"rgba32f": 16, "r32f": 4, "rgba16f": 8}[fmt]


# --------------------------------------------------------------------------------------------------- the judgement

def by_texel(where, values, size: int):
    """The readback's pixels placed at the texel each names: (grid NaN where none drew, facts)."""
    import numpy as np

    where = np.asarray(where, np.float32).ravel()
    values = np.asarray(values, np.float32).ravel()
    keys = where.astype(np.int64) - 1
    drawn = keys >= 0
    tx, ty = keys % WHERE_STRIDE, keys // WHERE_STRIDE
    inside = drawn & (tx < size) & (ty < size)
    grid = np.full((size, size), np.nan, np.float32)
    count = np.zeros((size, size), np.int64)
    np.add.at(count, (ty[inside], tx[inside]), 1)
    grid[ty[inside], tx[inside]] = values[inside]
    return grid, {"complete": bool((count == 1).all()), "missing": int((count == 0).sum()),
                  "repeated": int((count > 1).sum()), "stray": int((drawn & ~inside).sum())}


def bits_equal(a, b) -> bool:
    import numpy as np

    a, b = np.asarray(a, np.float32), np.asarray(b, np.float32)
    return a.shape == b.shape and bool(np.array_equal(a.view(np.uint32), b.view(np.uint32)))


def ulp(a, b):
    """Per-element float32 ulp distance (NaN anywhere: the largest)."""
    import numpy as np

    def ordered(x):
        i = np.asarray(x, np.float32).view(np.int32).astype(np.int64)
        return np.where(i < 0, -(i & 0x7fffffff), i)

    a, b = np.asarray(a, np.float32), np.asarray(b, np.float32)
    out = np.abs(ordered(a) - ordered(b))
    return np.where(np.isnan(a) | np.isnan(b), np.int64(1 << 40), out)


def within_bound(a, b, bound: int = FILTER_ULP_BOUND) -> bool:
    """Every element within ``bound`` float32 ulp, or within ``bound`` ulp of 1.0 absolutely (a value near 0 spans
    many tiny ulps for a difference no renderer could show); NaN on either side never passes."""
    import numpy as np

    a, b = np.asarray(a, np.float32), np.asarray(b, np.float32)
    if a.shape != b.shape:
        return False
    close = (ulp(a, b) <= bound) | (np.abs(a.astype(np.float64) - b.astype(np.float64)) <= bound * 2.0 ** -23)
    return bool((close & ~np.isnan(a) & ~np.isnan(b)).all())


def classify(height, bank, size: int) -> dict:
    """Neon Lake's two decisions on the filtered reads: water (an authored height of exactly 0) and the curved lake
    (``water && bank >= 1.0 / float(size - 1)``, in float32 as the shader computes it)."""
    import numpy as np

    height, bank = np.asarray(height, np.float32), np.asarray(bank, np.float32)
    water = height == np.float32(0.0)
    return {"water": water, "curved": water & (bank >= np.float32(1.0) / np.float32(size - 1))}


def fetch_checks(grids: dict, want, label: str) -> dict:
    """``grids``: the fetch (or vertex) target's per-texel reads; ``want`` the (size, size, 2) expectation."""
    return {f"{label}_complete": grids["facts"]["complete"],
            f"{label}_red_exact": bits_equal(grids["red"], want[..., 0]),
            f"{label}_green_exact": bits_equal(grids["green"], want[..., 1])}


def lattice_uv(size: int):
    """The filter pass's uv per texel of the lattice (float32 as the shader computes it)."""
    import numpy as np

    t = np.arange(LATTICE, dtype=np.float32)
    divisor = np.float32(LATTICE - 1)
    u = (t + np.float32(OFFSET[0])) / divisor
    v = (t + np.float32(OFFSET[1])) / divisor
    return np.meshgrid(u, v)


def cpu_bilinear(channel, size: int):
    """float64 bilinear of ``channel`` (size, size) at the lattice: sample_heightfield's own weights, the fact the
    hardware's 8-bit sub-texel weights are measured against (never a check: the GPUs agree with each other)."""
    import numpy as np

    u, v = lattice_uv(size)
    x = np.clip(u.astype(np.float64), 0.0, 1.0) * (size - 1)
    y = np.clip(v.astype(np.float64), 0.0, 1.0) * (size - 1)
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    x1, y1 = np.minimum(size - 1, x0 + 1), np.minimum(size - 1, y0 + 1)
    fx, fy = x - x0, y - y0
    c = np.asarray(channel, np.float64)
    near = c[y0, x0] * (1 - fx) + c[y0, x1] * fx
    far = c[y1, x0] * (1 - fx) + c[y1, x1] * fx
    return near * (1 - fy) + far * fy


def compare_filter(a: dict, b: dict, size: int) -> dict:
    """Two renderers' filter grids: the classification exact, the values within FILTER_ULP_BOUND."""
    import numpy as np

    ca, cb = classify(a["height"], a["bank"], size), classify(b["height"], b["bank"], size)
    facts = {key: int((ca[key] != cb[key]).sum()) for key in ("water", "curved")}
    for key in ("height", "bank"):
        facts[f"{key}_max_ulp"] = int(ulp(a[key], b[key]).max())
        facts[f"{key}_max_abs"] = float(np.nanmax(np.abs(np.asarray(a[key], np.float64) - b[key])))
    ok = all(facts[key] == 0 for key in ("water", "curved")) and all(
        within_bound(a[key], b[key]) for key in ("height", "bank"))
    facts["water_pixels"] = int(np.count_nonzero(ca["water"]))
    return {"pass": bool(ok), "facts": facts}


# --------------------------------------------------------------------------------------------------- the native run

def _program(packs: dict, *, overlay: bool = False, filter_mode: str = "linear"):
    from rendering.native.mode import ModePass, ModeTarget, PassGeometry, PassSampler, TargetAttachment

    field = PassSampler("uField", "field", filter=filter_mode, wrap="clamp")
    fetch_samplers = (field,) + ((PassSampler("uOverlay", "overlay", filter="nearest"),) if overlay else ())
    passes = (
        ModePass("fetch", packs["float_fetch_overlay.frag" if overlay else "float_fetch.frag"], "replace",
                 samplers=fetch_samplers, target="fetch"),
        ModePass("vertex", packs["float_vertex.frag"], "replace", samplers=(field,), target="vertex",
                 geometry=PassGeometry(packs["float_vertex.vert"], vertices="u_vertices")),
        ModePass("filter", packs["float_filter.frag"], "replace", samplers=(field,), target="filter"),
    )
    targets = tuple(ModeTarget(name, tuple(TargetAttachment(a, "r32f") for a in attachments),
                               size=(LATTICE, LATTICE) if name == "filter" else (SIZES[0], SIZES[0]),
                               allocation="exact") for name, attachments in TARGETS.items())
    return passes, targets


def _schema():
    import mesh_buffers

    return mesh_buffers.schema("float_textures", (("u_tick", "f64", 1), ("u_vertices", "u32", 1)), code=MODE_CODE)


def _settings(size: int) -> dict:
    return {"u_probe": [float(size), float(LATTICE - 1), 0.0, 0.0]}


def _state(scene) -> dict:
    return scene.mode.state()


def _settle(scene, until=None, timeout_s: float = SETTLE_S) -> dict:
    """Records until no texture job is pending and ``until(state)`` holds (bounded): the item draws the textures it
    held until a job's output is published (N3.8), so a readback before that reads the old picture."""
    deadline = time.monotonic() + timeout_s
    while True:
        scene.draw(1, u_tick=float(scene.step))
        state = _state(scene)
        jobs = state.get("texture_jobs") or {}
        if not jobs.get("pending") and (until is None or until(state)):
            return state
        if time.monotonic() > deadline:
            return state


def _uploaded(before: dict):
    return lambda state: state.get("texture_uploads", 0) > before.get("texture_uploads", 0)


def _readback(scene, size: int) -> dict:
    """Every target's per-texel reads after one more record (NaN where no texel drew)."""
    import numpy as np
    from scene_target_check import _metadata_readback

    scene.publish(u_tick=float(scene.step), u_vertices=6 * size * size)
    entries = _metadata_readback(scene)
    raw: dict[str, dict] = {name: {} for name in TARGETS}
    for entry in entries:
        target, _, attachment = entry["name"].partition(".")
        if target not in raw or entry.get("level", 0) != 0:
            continue
        width, height = entry["size"]
        cw, ch = entry["content"]
        if entry["format"] != "r32f" or len(entry["data"]) < width * height * 4:
            raise RuntimeError(f"{entry['name']}: not a complete r32f readback")
        raw[target][attachment] = np.frombuffer(entry["data"], "<f4")[:width * height].reshape(
            height, width)[height - ch:, :cw].copy()
    out = {}
    for target, attachments in TARGETS.items():
        side = LATTICE if target == "filter" else size
        grids = {}
        facts = None
        for attachment in attachments:
            if attachment == "where":
                continue
            grids[attachment], facts = by_texel(raw[target]["where"], raw[target][attachment], side)
        grids["facts"] = facts
        out[target] = grids
    return out


def _set_field(scene, record: dict, fmt: str, **control) -> dict:
    before = _state(scene)
    pixels, stored = core_pixels(record, fmt, **control)
    size = int(record["size"])
    scene.mode.texture("field", pixels, (size, size), format=stored)
    return _settle(scene, _uploaded(before))


def _resize(scene, size: int) -> None:
    scene.values["u_vertices"] = 6 * size * size
    scene.mode.settings(_settings(size))
    scene.mode.target_size("fetch", (size, size))
    scene.mode.target_size("vertex", (size, size))


def _save(arrays: dict, key: str, grids: dict) -> None:
    for target, values in grids.items():
        for name, grid in values.items():
            if name != "facts":
                arrays[f"{key}|{target}.{name}"] = grid


def _builds(state: dict) -> int:
    return int((state.get("texture_jobs") or {}).get("builds", -1))


def _failure(state: dict) -> str:
    return str(state.get("content_failure") or "")


def round_float_textures(harness, core, engine, app, api, packs, out):
    """The native side on one backend (``mesh_buffer_check``'s child)."""
    import numpy as np
    import probe_rings

    folder = harness._work(Path(out)) / "float_packs"
    packs = dict(packs, **{name: probe_rings.bake(text, name, folder) for name, text in shader_texts().items()})
    mb = harness._scenes()
    passes, targets = _program(packs)
    spec = mb.SceneSpec("float_textures", passes, targets, (), _settings(SIZES[0]), _schema(),
                        {"u_tick": 0.0, "u_vertices": 6 * SIZES[0] * SIZES[0]})
    host = harness._host(core, card=CARD)
    scene = None
    checks, facts, arrays = {}, {"route": None, "sizes": {}, "controls": {}}, {}
    before_live = core.composite_live()
    try:
        scene = harness.Scene(core, engine, host, spec, card=CARD, meshes=False)
        facts["route"] = (_state(scene).get("texture_jobs") or {}).get("route")
        # 1. The sweep: both formats, every size (a texture of another size and format each step: a rebind).
        for fmt in FORMATS:
            for size in SIZES:
                record = canonical(size)
                _resize(scene, size)
                state = _set_field(scene, record, fmt)
                grids = _readback(scene, size)
                want = expected(record, fmt)
                label = f"{fmt}_{size}"
                checks.update({f"{label}_{k}": v for k, v in fetch_checks(grids["fetch"], want, "fetch").items()})
                checks.update({f"{label}_{k}": v for k, v in fetch_checks(grids["vertex"], want, "vertex").items()})
                checks[f"{label}_vertex_lod_matches_fragment_lod"] = within_bound(grids["vertex"]["lod"],
                                                                                  grids["fetch"]["lod"])
                checks[f"{label}_filter_complete"] = grids["filter"]["facts"]["complete"]
                lod_ulp = ulp(grids["fetch"]["lod"], want[..., 0])
                cpu = cpu_bilinear(want[..., 0], size)
                cpu_class = classify(cpu.astype(np.float32), cpu_bilinear(want[..., 1], size).astype(np.float32),
                                     size)
                got_class = classify(grids["filter"]["height"], grids["filter"]["bank"], size)
                facts["sizes"][label] = {
                    "builds": _builds(state), "lod_at_centres_max_ulp": int(lod_ulp.max()),
                    "filter_vs_cpu_float64": {key: int((cpu_class[key] != got_class[key]).sum())
                                              for key in ("water", "curved")},
                    "filter_height_vs_cpu_max_abs": float(np.nanmax(np.abs(grids["filter"]["height"] - cpu)))}
                _save(arrays, f"{api}|{fmt}|{size}", grids)
        # 2. The controls: flipped rows and RGBA16F storage leave the exact reads (the classification counted).
        for size in CONTROL_SIZES:
            record = canonical(size)
            _resize(scene, size)
            for control, options in (("flipped_rows", {"flip": True}), ("rgba16f_storage", {"half": True})):
                _set_field(scene, record, "rgba32f", **options)
                grids = _readback(scene, size)
                want = expected(record, "rgba32f")
                result = fetch_checks(grids["fetch"], want, "fetch")
                checks[f"control_{control}_{size}_leaves_exact"] = not (result["fetch_red_exact"]
                                                                        and result["fetch_green_exact"])
                reference = classify(cpu_bilinear(want[..., 0], size).astype(np.float32),
                                     cpu_bilinear(want[..., 1], size).astype(np.float32), size)
                got = classify(grids["filter"]["height"], grids["filter"]["bank"], size)
                facts["controls"][f"{control}_{size}"] = {
                    "red_max_ulp": int(ulp(grids["fetch"]["red"], want[..., 0]).max()),
                    "green_max_ulp": int(ulp(grids["fetch"]["green"], want[..., 1]).max()),
                    "classification_changed": {k: int((reference[k] != got[k]).sum()) for k in ("water", "curved")}}
        # 3. Replacement mid-run: the same size (new data), then another size (the texture alone), no build.
        record = canonical(REPLACE_SIZE)
        _resize(scene, REPLACE_SIZE)
        _set_field(scene, record, "rgba32f")
        _readback(scene, REPLACE_SIZE)
        start = _state(scene)
        changed = canonical(REPLACE_SIZE, scale=0.75)
        same = _set_field(scene, changed, "rgba32f")
        grids = _readback(scene, REPLACE_SIZE)
        checks.update({f"replace_same_size_{k}": v for k, v in
                       fetch_checks(grids["fetch"], expected(changed, "rgba32f"), "fetch").items()})
        checks["replace_same_size_no_build"] = _builds(same) == _builds(start) >= 1
        smaller = canonical(RESIZED)
        other = _set_field(scene, smaller, "rgba32f")
        checks["replace_other_size_no_build"] = _builds(other) == _builds(start)
        checks["replace_other_size_rebinds"] = ((other.get("texture_jobs") or {}).get("rebinds", 0)
                                                > (same.get("texture_jobs") or {}).get("rebinds", 0))
        _resize(scene, RESIZED)
        grids = _readback(scene, RESIZED)
        checks.update({f"replace_other_size_{k}": v for k, v in
                       fetch_checks(grids["fetch"], expected(smaller, "rgba32f"), "fetch").items()})
        facts["replacement"] = {"builds": [_builds(start), _builds(same), _builds(other), _builds(_state(scene))],
                                "route": (other.get("texture_jobs") or {}).get("route")}
        # 4. Nothing uploaded at rest (records keep coming; no texture changes).
        live, state = core.composite_live(), _state(scene)
        for _ in range(REST_RECORDS):
            scene.draw(1, u_tick=float(scene.step))
        live_after, state_after = core.composite_live(), _state(scene)
        checks["rest_uploads_nothing"] = live_after["mode_texture_uploads"] == live["mode_texture_uploads"]
        checks["rest_submits_no_job"] = ((state_after.get("texture_jobs") or {}).get("submitted")
                                         == (state.get("texture_jobs") or {}).get("submitted"))
        checks["rest_records_drawn"] = state_after.get("records", 0) >= state.get("records", 0) + REST_RECORDS - 1
        # 5. The overlay of a grown grid at 257 x 257: the byte counts, then released once the grid no longer grows.
        size = SIZES[-1]
        record = canonical(size)
        _resize(scene, size)
        facts["overlay"] = {}
        for phase in ("released", "control_left_bound"):
            grown_passes, _ = _program(packs, overlay=True)
            scene.mode.program(grown_passes, _settings(size), targets=targets)
            _resize(scene, size)
            _set_field(scene, record, "rgba32f")
            before = _state(scene)
            scene.mode.texture("overlay", bytes(texture_bytes(size, "r32f")), (size, size), format="r32f")
            _settle(scene, _uploaded(before))
            grids = _readback(scene, size)
            live = core.composite_live()
            want_bytes = texture_bytes(size, "rgba32f") + texture_bytes(size, "r32f")
            if phase == "released":
                checks.update({f"overlay_grown_{k}": v for k, v in
                               fetch_checks(grids["fetch"], expected(record, "rgba32f"), "fetch").items()})
                checks["overlay_byte_counts_at_257"] = (live["mode_textures"] == 2
                                                        and live["mode_texture_bytes"] == want_bytes)
            # The grid shrinks: the ungrown build (no overlay sampler), and the overlay removed (not in the control).
            plain_passes, _ = _program(packs)
            scene.mode.program(plain_passes, _settings(size), targets=targets)
            _resize(scene, size)
            if phase == "released":
                scene.mode.remove_texture("overlay")
            _settle(scene)
            live = core.composite_live()
            released = live["mode_textures"] == 1 and live["mode_texture_bytes"] == texture_bytes(size, "rgba32f")
            facts["overlay"][phase] = {"textures": live["mode_textures"], "bytes": live["mode_texture_bytes"]}
            if phase == "released":
                checks["overlay_released_when_not_grown"] = released
                grids = _readback(scene, size)
                checks.update({f"overlay_ungrown_{k}": v for k, v in
                               fetch_checks(grids["fetch"], expected(record, "rgba32f"), "fetch").items()})
            else:
                checks["control_overlay_left_bound_holds_its_bytes"] = not released
                scene.mode.remove_texture("overlay")
                _settle(scene)
        # 6. The linear gate: the faked device refuses a linear float32 read with its reason, a nearest one draws, an
        #    RGBA8 field drawn linearly is refused once replaced by floats; the real device draws again.
        facts["gate"] = {}
        core.module.compute_control(json.dumps({"no_float32_linear": True}))
        try:
            linear_passes, _ = _program(packs)
            scene.mode.program(linear_passes, _settings(size), targets=targets)
            _resize(scene, size)
            refused = _settle(scene, lambda s: bool(s.get("content_failing")))
            facts["gate"]["faked_linear"] = {"failing": refused.get("content_failing"), "reason": _failure(refused)}
            checks["gate_faked_device_refuses_linear_float32"] = bool(refused.get("content_failing")) and (
                "filters the item texture 'field' linearly" in _failure(refused))
            nearest_passes, _ = _program(packs, filter_mode="nearest")
            scene.mode.program(nearest_passes, _settings(size), targets=targets)
            _resize(scene, size)
            nearest = _settle(scene, lambda s: not s.get("content_failing"))
            checks["gate_faked_device_draws_nearest"] = not nearest.get("content_failing")
            # An RGBA8 field (under the nearest build), then the linear build over it: drawn; then the field replaced
            # by floats of the same size (the rebind path, no build): refused with the same reason.
            before = _state(scene)
            scene.mode.texture("field", bytes(size * size * 4), (size, size))
            _settle(scene, _uploaded(before))
            scene.mode.program(linear_passes, _settings(size), targets=targets)
            _resize(scene, size)
            eight = _settle(scene, lambda s: not s.get("content_failing"))
            checks["gate_faked_device_draws_rgba8_linear"] = not eight.get("content_failing")
            _set_field(scene, record, "rgba32f")
            again = _settle(scene, lambda s: bool(s.get("content_failing")))
            facts["gate"]["replaced_by_floats"] = {"failing": again.get("content_failing"),
                                                   "reason": _failure(again)}
            checks["gate_replacement_by_floats_refused"] = bool(again.get("content_failing")) and (
                "filters the item texture 'field' linearly" in _failure(again))
        finally:
            core.module.compute_control(json.dumps({"no_float32_linear": False}))
        recovered_passes, _ = _program(packs)
        scene.mode.program(recovered_passes, _settings(size), targets=targets)
        _resize(scene, size)
        _set_field(scene, record, "rgba32f")
        recovered = _settle(scene, lambda s: not s.get("content_failing"))
        checks["gate_real_device_draws_again"] = not recovered.get("content_failing")
        facts["gate"]["device"] = {k: ((recovered.get("storage") or {}).get("device") or {}).get(k)
                                   for k in ("linear_filter_formats", "float32_linear_control")}
        grids = _readback(scene, size)
        checks.update({f"gate_recovered_{k}": v for k, v in
                       fetch_checks(grids["fetch"], expected(record, "rgba32f"), "fetch").items()})
        state = _state(scene)
        checks["no_textures_lost"] = not state.get("textures_lost")
        facts["final_state"] = {k: state.get(k) for k in ("texture_jobs", "texture_uploads", "records",
                                                          "content_failing", "content_failure", "textures_lost")}
    finally:
        try:
            if scene is not None:
                harness._close(scene, host, app)
        finally:
            host.close()
            harness.host_check._flush_deletes(app)
    live = core.composite_live()
    keys = ("items", "mode_sources", "mode_resources", "mode_textures", "mode_texture_bytes", "mode_texture_images",
            "mode_texture_image_bytes", "scene_targets", "scene_target_textures", "scene_target_bytes",
            "scene_target_readbacks")
    checks["teardown_to_zero"] = all(live.get(key) == 0 for key in keys)
    facts["teardown"] = {key: live.get(key) for key in keys}
    facts["uploads_in_run"] = live.get("mode_texture_uploads", 0) - before_live.get("mode_texture_uploads", 0)
    np.savez_compressed(frames_path(out, api), **arrays)
    failed = sorted(k for k, v in checks.items() if not v)
    return {"pass": not failed, "failed": failed, "checks": checks, "facts": facts}


# --------------------------------------------------------------------------------------------------- the reference

_FULL_VERT = """#version 440
layout(location = 0) out vec2 v_uv;
void main()
{
    vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
    v_uv = p;
    gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}
"""


class _Reference:
    """Python's renderer: the product's HeightfieldTexture (its upload, filter and wrap) and the same shader text, drawn
    into R32F attachments in an offscreen OpenGL context."""

    def __init__(self) -> None:
        from rendering.quick.offscreen_target import OffscreenRenderTarget

        self.context = OffscreenRenderTarget(4, 4, label="n55-float-reference")
        self.programs: dict[str, int] = {}
        self.deletes: list = []

    def program(self, vertex: str, fragment: str) -> int:
        from rendering.quick.render.gl_resources import compile_program

        key = vertex + fragment
        if key not in self.programs:
            self.programs[key] = compile_program(vertex, fragment, label="n55 float reference")
        return self.programs[key]

    def draw(self, field, size: int) -> dict:
        """Every target's per-texel reads over ``field`` (a prepared HeightfieldTexture)."""
        from OpenGL import GL as gl

        texts = shader_texts()
        out = {}
        ubo = (ctypes.c_uint * 1)()
        gl.glCreateBuffers(1, ubo)
        block = struct.pack("<4ffI8x", float(size), float(LATTICE - 1), 0.0, 0.0, 0.0, 6 * size * size)
        gl.glNamedBufferData(int(ubo[0]), len(block), block, gl.GL_STATIC_DRAW)
        vao = (ctypes.c_uint * 1)()
        gl.glCreateVertexArrays(1, vao)
        try:
            for target, attachments in TARGETS.items():
                side = LATTICE if target == "filter" else size
                if target == "vertex":
                    program = self.program(texts["float_vertex.vert"], texts["float_vertex.frag"])
                    count = 6 * size * size
                else:
                    program = self.program(_FULL_VERT, texts[f"float_{target}.frag"])
                    count = 3
                planes = self._run(program, int(ubo[0]), int(vao[0]), field, side, len(attachments), count)
                named = dict(zip(attachments, planes))
                grids, facts = {}, None
                for attachment in attachments:
                    if attachment != "where":
                        grids[attachment], facts = by_texel(named["where"], named[attachment], side)
                grids["facts"] = facts
                out[target] = grids
        finally:
            gl.glDeleteBuffers(1, ubo)
            gl.glDeleteVertexArrays(1, vao)
        return out

    @staticmethod
    def _run(program: int, ubo: int, vao: int, field, side: int, planes: int, count: int) -> list:
        import numpy as np
        from OpenGL import GL as gl

        textures = (ctypes.c_uint * planes)()
        gl.glCreateTextures(gl.GL_TEXTURE_2D, planes, textures)
        fbo = (ctypes.c_uint * 1)()
        gl.glCreateFramebuffers(1, fbo)
        try:
            for i in range(planes):
                gl.glTextureStorage2D(int(textures[i]), 1, gl.GL_R32F, side, side)
                gl.glNamedFramebufferTexture(int(fbo[0]), gl.GL_COLOR_ATTACHMENT0 + i, int(textures[i]), 0)
            buffers = (ctypes.c_uint * planes)(*[gl.GL_COLOR_ATTACHMENT0 + i for i in range(planes)])
            gl.glNamedFramebufferDrawBuffers(int(fbo[0]), planes, buffers)
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, int(fbo[0]))
            gl.glViewport(0, 0, side, side)
            gl.glDisable(gl.GL_BLEND)
            gl.glDisable(gl.GL_DEPTH_TEST)
            gl.glDisable(gl.GL_CULL_FACE)
            zero = (ctypes.c_float * 4)(0.0, 0.0, 0.0, 0.0)
            for i in range(planes):
                gl.glClearBufferfv(gl.GL_COLOR, i, zero)
            gl.glUseProgram(program)
            gl.glBindBufferBase(gl.GL_UNIFORM_BUFFER, 18, ubo)
            gl.glBindVertexArray(vao)
            with field.bound(1):
                gl.glDrawArrays(gl.GL_TRIANGLES, 0, count)
            gl.glBindVertexArray(0)
            gl.glFinish()
            out = []
            gl.glBindFramebuffer(gl.GL_READ_FRAMEBUFFER, int(fbo[0]))
            gl.glPixelStorei(gl.GL_PACK_ALIGNMENT, 4)
            for i in range(planes):
                gl.glReadBuffer(gl.GL_COLOR_ATTACHMENT0 + i)
                data = (ctypes.c_float * (side * side))()
                gl.glReadPixels(0, 0, side, side, gl.GL_RED, gl.GL_FLOAT, data)
                out.append(np.frombuffer(data, np.float32).reshape(side, side).copy())
            return out
        finally:
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, 0)
            gl.glDeleteFramebuffers(1, fbo)
            gl.glDeleteTextures(planes, textures)

    def close(self) -> None:
        from rendering.quick.render.gl_resources import delete_program

        with self.context.current():
            for program in self.programs.values():
                delete_program(program)
        self.context.close()


def round_reference(out) -> dict:
    """The Python side (``mesh_buffer_check``'s reference child): every format and size, the frames saved."""
    import numpy as np
    from rendering.quick.scene3d.heightfield import HeightfieldTexture

    arrays, checks = {}, {}
    reference = _Reference()
    try:
        with reference.context.current():
            for fmt in FORMATS:
                field = HeightfieldTexture("n55 reference", components=2 if fmt == "rgba32f" else 1)
                try:
                    for size in SIZES:
                        record = canonical(size)
                        field.ensure(size, python_bytes(record, fmt))
                        grids = reference.draw(field, size)
                        result = fetch_checks(grids["fetch"], expected(record, fmt), "fetch")
                        checks.update({f"{fmt}_{size}_{k}": v for k, v in result.items()})
                        _save(arrays, f"reference|{fmt}|{size}", grids)
                finally:
                    field.release()
    finally:
        reference.close()
    np.savez_compressed(frames_path(out, "reference"), **arrays)
    failed = sorted(k for k, v in checks.items() if not v)
    return {"pass": not failed, "failed": failed, "checks": checks}


# --------------------------------------------------------------------------------------------------- the rules

def cross_compare(out) -> dict:
    """Rule (a): native OpenGL against the reference; rule (b): native Vulkan against native OpenGL. Every texel of
    the exact reads bit-equal, the filter's classification exact and its values within FILTER_ULP_BOUND."""
    import numpy as np

    def load(name):
        path = frames_path(out, name)
        return dict(np.load(path)) if path.exists() else None

    frames = {name: load(name) for name in ("reference", "opengl", "vulkan")}
    result: dict = {}
    for rule, (left, right) in (("rule_a", ("opengl", "reference")), ("rule_b", ("vulkan", "opengl"))):
        a, b = frames[left], frames[right]
        if a is None or b is None:
            result[rule] = {"pass": None, "missing": [n for n, f in ((left, a), (right, b)) if f is None]}
            continue
        compared, ok = {}, True
        for fmt in FORMATS:
            for size in SIZES:
                key = f"{fmt}|{size}"
                exact = all(bits_equal(a[f"{left}|{key}|{t}.{n}"], b[f"{right}|{key}|{t}.{n}"])
                            for t in ("fetch", "vertex") for n in ("red", "green"))
                lod = all(within_bound(a[f"{left}|{key}|{t}.lod"], b[f"{right}|{key}|{t}.lod"])
                          for t in ("fetch", "vertex"))
                exact = exact and lod
                filt = compare_filter({n: a[f"{left}|{key}|filter.{n}"] for n in ("height", "bank")},
                                      {n: b[f"{right}|{key}|filter.{n}"] for n in ("height", "bank")}, size)
                compared[key] = {"fetch_vertex_exact": exact, **filt}
                ok = ok and exact and filt["pass"]
        result[rule] = {"pass": ok, "compared": compared}
    return result


__all__ = ["round_float_textures", "round_reference", "cross_compare", "shader_texts", "bake"]
