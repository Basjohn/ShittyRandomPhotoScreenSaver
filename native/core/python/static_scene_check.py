"""N6.2 retained corner proof, optional ``mesh_buffer_check --rounds static_scene``.

No graphics, stream, validation or lifecycle owner of its own. The existing
mesh-buffer API children load this module and own all native execution. These
shaders are harness-only, baked separately without changing product packs.
The contact term is analytic corner ambient shading, not a cast-shadow proof;
roughness uses a bounded Blinn lobe. No EB settings/camera/framing are touched.
"""
from __future__ import annotations

from dataclasses import replace
import math
import struct

CARD = (960, 540)
BASE_CAMERA = (.45, .42, 10.5, .75)
LOOK = (0., 1., -3.2)
BLOCK = """layout(std140, binding=18) uniform CornerDraw {
    mat4 u_viewprojection;
    vec4 u_eye;
    vec2 u_target_px;
    vec4 u_scene_item;
    vec4 u_light; // direction xyz, unused
    vec4 u_material; // roughness, contact strength, debug (0 shaded/1 receiver/2 normal), normal detail
    vec4 u_corner; // depth, bevel, unused, unused
};
"""
VERT = "#version 440\n//@target_clip\n" + BLOCK + """
layout(location=0) in vec3 aPosition;
layout(location=1) in vec3 aNormal;
layout(location=2) in vec4 aTangent;
layout(location=3) in vec2 aReceiver;
layout(location=4) in float aMaterial;
layout(location=0) out vec3 vPosition;
layout(location=1) out vec3 vNormal;
layout(location=2) out vec4 vTangent;
layout(location=3) out vec2 vReceiver;
layout(location=4) out float vMaterial;
layout(location=5) out vec3 vEye;
void main() {
    gl_Position=srpssTargetClip(u_viewprojection*vec4(aPosition,1.0),u_scene_item.zw,u_target_px);
    vPosition=aPosition; vNormal=aNormal; vTangent=aTangent;
    vReceiver=aReceiver; vMaterial=aMaterial; vEye=u_eye.xyz;
}
"""
FRAG = "#version 440\n" + BLOCK + """
layout(location=0) in vec3 vPosition;
layout(location=1) in vec3 vNormal;
layout(location=2) in vec4 vTangent;
layout(location=3) in vec2 vReceiver;
layout(location=4) in float vMaterial;
layout(location=5) in vec3 vEye;
layout(location=0) out vec4 fragColor;
void main() {
    vec3 n=normalize(vNormal), t=normalize(vTangent.xyz);
    vec3 b=cross(n,t)*vTangent.w;
    n=normalize(n+u_material.w*(sin(vReceiver.x*9.0)*t+sin(vReceiver.y*9.0)*b));
    if (u_material.z>1.5) { fragColor=vec4(n*0.5+0.5,1.0); return; }
    // Unfolded, metre-spaced receiver grid. Derivatives keep distant/grazing lines stable.
    vec2 edge=abs(fract(vReceiver-0.5)-0.5);
    vec2 aa=max(fwidth(vReceiver),vec2(0.0001));
    float grid=1.0-min(min(edge.x/aa.x,edge.y/aa.y),1.0);
    vec3 base=mix(vec3(0.44,0.55,0.62),vec3(0.69,0.49,0.30),vMaterial);
    if (u_material.z>0.5) {
        fragColor=vec4(mix(vec3(fract(vReceiver.x*0.125),fract(vReceiver.y*0.125),0.4),vec3(0.95),grid),1.0);
        return;
    }
    vec3 l=normalize(u_light.xyz), view=normalize(vEye-vPosition);
    float rough=clamp(u_material.x,0.05,1.0);
    float exponent=max(2.0,2.0/(rough*rough)-2.0);
    float spec=pow(max(dot(n,normalize(l+view)),0.0),exponent)*(1.0-0.65*rough);
    float contact=1.0-u_material.y*exp(-2.5*(vPosition.y+vPosition.z+u_corner.x));
    vec3 colour=base*(0.20*contact+0.70*max(dot(n,l),0.0))+vec3(0.42)*spec;
    colour*=1.0-0.10*grid;
    fragColor=vec4(clamp(colour,0.0,1.0),1.0);
}
"""


def bake_packs(out):
    """Use the existing shader baker, but leave every existing pack unchanged."""
    import probe_rings
    from rendering.gl_programs.conventions import SRPSS_TARGET_CLIP_VERTEX_GLSL

    folder = out / "work" / "packs"
    for name, source in (("static_corner.vert", VERT), ("static_corner.frag", FRAG)):
        source = source.replace("//@target_clip\n", SRPSS_TARGET_CLIP_VERTEX_GLSL)
        (folder / (name + ".qsb")).write_bytes(probe_rings.bake(source, name, folder / "static_src"))


def camera_record(camera, card=CARD):
    """One CPU matrix and the existing framed-camera projection/conventions owner.

    This harness pose is independent of every mode's authored camera. Camera
    trigonometry and lens construction never run per vertex or in a backend.
    """
    import numpy as np
    from core.settings import framed_camera as fc

    azimuth, elevation, distance, fov = camera
    eye = np.asarray(LOOK) + distance*np.asarray([math.sin(azimuth)*math.cos(elevation),
                     math.sin(elevation), math.cos(azimuth)*math.cos(elevation)])
    back = eye-np.asarray(LOOK)
    back /= np.linalg.norm(back)
    right = np.cross([0., 1., 0.], back)
    right /= np.linalg.norm(right)
    up = np.cross(back, right)
    view = np.identity(4)
    view[:3, :3] = [right, up, back]
    view[:3, 3] = -view[:3, :3]@eye
    projection = np.asarray(fc.perspective_matrix(fc.viewport_tangents(math.degrees(fov), card[0]/card[1]), .1, 100.)).reshape(4, 4, order="F")
    return {"u_viewprojection": (projection@view).flatten(order="F").tolist(), "u_eye": [*eye.tolist(), 0.]}


def layout():
    from core.scene_geometry import VERTEX_STRIDE
    from rendering.native.mode import MeshAttribute, RecordLayout

    return RecordLayout(VERTEX_STRIDE, (MeshAttribute("aPosition", 3, 0), MeshAttribute("aNormal", 3, 12),
                         MeshAttribute("aTangent", 4, 24), MeshAttribute("aReceiver", 2, 40),
                         MeshAttribute("aMaterial", 1, 48)))


def scene_spec(harness, packs, api, shape):
    from core.scene_geometry import floor_wall_corner
    from rendering.native.mode import ModePass, PassGeometry

    mb = harness._scenes()
    mesh = floor_wall_corner(shape)
    geometry = PassGeometry(packs["static_corner.vert"], mesh="corner", cull="back", front_face="u_front_cw")
    record = {**camera_record(BASE_CAMERA), "u_light": [-0.4, 0.65, 0.8, 0.0],
              "u_material": [0.48, 0.85, 0.0, 0.0]}
    schema = mb.schema("static_corner", tuple((key, "f64", len(value)) for key, value in record.items()), code=237)
    return mb.SceneSpec("static_corner", (ModePass("corner", packs["static_corner.frag"], "replace", target="scene",
                        depth_test="less", depth_write=True, geometry=geometry),), (mb._target(depth=True),), (),
                        {"u_corner": [shape.depth, shape.bevel, 0., 0.], "u_front_cw": harness._front_cw(api)},
                        schema, record, (("corner", mesh.vertices, layout(), None, None),))


def retained_checks(before, after):
    """Counter contract rejects a redraw path which reuploads or rebuilds on orbit."""
    keys = ("mesh_buffers_mesh_uploads", "mesh_buffers_mesh_bytes", "mesh_buffers_buffers_created",
            "mesh_buffers_meshes", "mesh_buffers_arenas", "mesh_buffers_arena_bytes")
    return {key: before["live"][key] == after["live"][key] for key in keys} | {
        "generation": before["state"]["mesh_buffers"]["generation"] == after["state"]["mesh_buffers"]["generation"]}


def altered(vertices, *, normals=False, winding=False):
    """Named negative controls corrupt exactly one construction contract."""
    from core.scene_geometry import VERTEX_STRIDE

    data = bytearray(vertices)
    if normals:
        for offset in range(0, len(data), VERTEX_STRIDE):
            normal = struct.unpack_from("<3f", data, offset + 12)
            struct.pack_into("<3f", data, offset + 12, *(-v for v in normal))
    if winding:
        for offset in range(0, len(data), 3 * VERTEX_STRIDE):
            second, third = offset + VERTEX_STRIDE, offset + 2 * VERTEX_STRIDE
            data[second:third], data[third:third+VERTEX_STRIDE] = data[third:third+VERTEX_STRIDE], data[second:third]
    return bytes(data)


def round_static_scene(harness, core, engine, app, api, packs, out):
    import numpy as np
    from PIL import Image
    from core.scene_geometry import CornerShape, floor_wall_corner
    from mesh_retarget_check import edge_checks, _generation

    def _snapshot(core, scene):
        return {"live": core.composite_live(), "state": scene.mode.state()}

    shape = CornerShape()
    spec = scene_spec(harness, packs, api, shape)
    host = harness._host(core, card=CARD)
    scene = None
    checks, facts, images = {}, {"shape_key": shape.key, "units": "metres", "vertex_stride": layout().stride}, {}
    try:
        start = core.composite_live()
        scene = harness.Scene(core, engine, host, spec, card=CARD)
        images["baseline"] = scene.pixels(app)
        before = _snapshot(core, scene)
        facts["first_upload"] = {"before": start, "after": before}
        checks["one_mesh_upload"] = before["live"]["mesh_buffers_mesh_uploads"]-start["mesh_buffers_mesh_uploads"] == 1
        checks["one_initial_build"] = before["state"]["mesh_buffers"]["generation"] == 1
        checks["pixels_present"] = int(np.any(images["baseline"][..., :3] > 8, axis=2).sum()) > 10000
        phases = (("orbit_left", {"u_camera": [-0.62, 0.42, 10.5, .75]}),
                  ("orbit_right", {"u_camera": [.78, .42, 10.5, .75]}),
                  ("grazing", {"u_camera": [.30, .10, 11.5, .75]}),
                  ("distance", {"u_camera": [.45, .42, 18.0, .75]}),
                  ("receiver", {"u_camera": BASE_CAMERA, "u_material": [.48, .85, 1., 0.]}),
                  ("normals", {"u_material": [.48, .85, 2., 0.]}),
                  ("rough", {"u_material": [.95, .85, 0., 0.]}),
                  ("smooth", {"u_material": [.12, .85, 0., 0.]}),
                  ("no_contact", {"u_material": [.48, 0., 0., 0.]}),
                  ("light_moved", {"u_material": [.48, .85, 0., 0.], "u_light": [.8, .4, .1, 0.]}))
        for name, changes in phases:
            if "u_camera" in changes:
                changes = dict(changes)
                changes.update(camera_record(changes.pop("u_camera")))
            images[name] = scene.pixels(app, **changes)
            checks[name+"_changes_pixels"] = harness._compare(images["baseline"], images[name])["past1"] > 100
        after = _snapshot(core, scene)
        checks.update({"orbit_and_material_retained_"+k: v for k, v in retained_checks(before, after).items()})
        facts["orbit_before_after"] = {"before": before, "after": after}
        # Return every dynamic input to its baseline before corrupting geometry.
        checks["restore_exact"] = np.array_equal(images["baseline"], scene.pixels(app, **spec.record))
        # Resize the existing card/target with its mesh retained; the hidden host
        # remains large enough for both sizes and never becomes a visible window.
        before_resize = _snapshot(core, scene)
        for size, label in (((480, 270), "resized_card"), (CARD, "resize_restored")):
            scene.card = size
            scene.mode.composite.set(rect=[0., 0., float(size[0]), float(size[1])], coverage=None,
                                     quarters=0, visible=True)
            scene.mode.card(harness._card(size, 1.0))
            images[label] = scene.pixels(app)
            checks[label+"_size"] = images[label].shape == (size[1], size[0], 4)
        checks["resize_restores_exact"] = np.array_equal(images["baseline"], images["resize_restored"])
        checks.update({"resize_retained_"+k: v for k, v in retained_checks(before_resize, _snapshot(core, scene)).items()})
        vertices = spec.meshes[0][1]
        for name, data in (("reversed_normals", altered(vertices, normals=True)),
                           ("reversed_winding", altered(vertices, winding=True))):
            scene.mode.mesh("corner", data, layout())
            images[name] = scene.pixels(app)
            checks[name+"_control_differs"] = harness._compare(images["baseline"], images[name])["past1"] > 1000
        checks["reversed_winding_draws_nothing"] = not bool(images["reversed_winding"][..., :3].any())
        scene.mode.mesh("corner", vertices, layout())
        checks["geometry_restore_exact"] = np.array_equal(images["baseline"], scene.pixels(app))
        changed_shape = replace(shape, bevel=.85)
        changed = floor_wall_corner(changed_shape)
        before = _snapshot(core, scene)
        scene.mode.mesh("corner", changed.vertices, layout())
        images["shape_changed"] = scene.pixels(app)
        after = _snapshot(core, scene)
        checks.update({"shape_replace_"+k: v for k, v in edge_checks(before, after, buffers=1).items()})
        checks["shape_replace_one_upload"] = after["live"]["mesh_buffers_mesh_uploads"]-before["live"]["mesh_buffers_mesh_uploads"] == 1
        checks["shape_replace_changes_pixels"] = harness._compare(images["baseline"], images["shape_changed"])["past1"] > 100
        facts["shape_replacement"] = {"key": changed.key, "before": before, "after": after}
        detail_shape = replace(shape, bevel_segments=4)
        detail = floor_wall_corner(detail_shape)
        before = _snapshot(core, scene)
        scene.mode.mesh("corner", detail.vertices, layout())
        images["detail_changed"] = scene.pixels(app)
        after = _snapshot(core, scene)
        checks.update({"detail_replace_"+k: v for k, v in edge_checks(before, after, buffers=1).items()})
        checks["detail_replace_one_upload"] = after["live"]["mesh_buffers_mesh_uploads"]-before["live"]["mesh_buffers_mesh_uploads"] == 1
        checks["detail_changes_count_and_pixels"] = detail.vertex_count != len(vertices)//layout().stride and harness._compare(images["baseline"], images["detail_changed"])["past1"] > 100
        facts["detail_replacement"] = {"key": detail.key, "before": before, "after": after}
        # Exercise the existing harness-only device-loss lifecycle with this actual
        # mesh. This destroys/recreates native resources, not the physical driver.
        from device_loss_check import judge_loss

        scene.mode.mesh("corner", vertices, layout())
        checks["before_device_loss_exact"] = np.array_equal(images["baseline"], scene.pixels(app))
        host.force_device_loss(swap_device=True)
        images["device_lost_waiting"] = scene.pixels(app)
        for _ in range(3):
            app.processEvents()
            host.frames(1)
        lost = scene.mode.state()
        checks["device_loss_requires_mesh_resend"] = "corner" in str(lost.get("last_reason")) and not bool(images["device_lost_waiting"][..., :3].any())
        before_resend = core.composite_live()
        scene.mode.mesh("corner", vertices, layout())
        images["device_loss_recovered"] = scene.pixels(app)
        checks["device_loss_resend_exact"] = np.array_equal(images["baseline"], images["device_loss_recovered"])
        checks["device_loss_resend_one_upload"] = core.composite_live()["mesh_buffers_mesh_uploads"]-before_resend["mesh_buffers_mesh_uploads"] == 1
        host_state = host.state()
        losses = host_state.get("device_losses") or []
        checks["one_device_loss_recorded"] = len(losses) == 1
        if losses:
            checks.update({"device_loss_"+key: value for key, value in judge_loss(losses[-1], host_state,
                          vulkan=api == "vulkan", swap=True).items()})
        facts["device_loss"] = {"waiting": lost, "host": host_state, "resend_before": before_resend,
                                "resend_after": core.composite_live()}
        facts["state"] = scene.mode.state()
    finally:
        if scene is not None:
            harness._close(scene, host, app)
        host.close()
        harness.host_check._flush_deletes(app)

    # Existing reconstruction test owns actual scene-graph invalidation and fresh
    # native host. Use its default card so its target-readback oracle stays exact.
    default_host = harness._host(core)
    resized = harness.Scene(core, engine, default_host, spec)
    try:
        expected = resized.pixels(app)
        images["card_size"] = expected
        checks["smaller_card_draws"] = bool(expected[..., :3].any())
    finally:
        harness._close(resized, default_host, app)
        default_host.close()
        harness.host_check._flush_deletes(app)
    _generation(harness, core, engine, app, spec, "corner", spec.meshes[0][1], layout(), expected, checks, facts)
    retired = core.composite_live()
    keys = ("items", "mode_sources", "mode_resources", "scene_targets", "scene_target_textures", "scene_target_bytes",
            "mesh_buffers_meshes", "mesh_buffers_mesh_bytes", "mesh_buffers_mesh_images", "mesh_buffers_streams",
            "mesh_buffers_arenas", "mesh_buffers_arena_bytes")
    checks["retired_to_zero"] = all(retired.get(key) == 0 for key in keys)
    facts["retired"] = {key: retired.get(key) for key in keys}
    for name, pixels in images.items():
        Image.fromarray(pixels).save(out / f"static_scene_{api}_{name}.png")
    np.savez_compressed(out / f"static_scene_{api}.npz", **images)
    harness._sheet(out, f"static_scene_{api}_sheet.png", images)
    return {"pass": all(checks.values()), "checks": checks, "facts": facts,
            "not_verified": ["physical driver fault recovery", "mode integration", "cast shadows", "timing acceptance"]}


def cross_compare(harness, out):
    """Native Vulkan versus native OpenGL: existing geometry tolerance and no new relaxation."""
    import numpy as np

    with np.load(out / "static_scene_opengl.npz") as gl, np.load(out / "static_scene_vulkan.npz") as vk:
        compared = {name: harness.pt.judge(vk[name], gl[name], harness.GEOMETRY_TOLERANCE) for name in gl.files}
    return {"pass": all(result["pass"] for result in compared.values()), "compared": compared}
