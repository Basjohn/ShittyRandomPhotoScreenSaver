// The entries that set the harness's switches (harness_switches.h, vulkan_harness.h) and the forced failures
// (module_harness.h).
#include "module_harness.h"
#include "module_shared.h"

#include "harness_switches.h"
#include "pipeline_door.h"
#include "vulkan_harness.h"

#include <QtCore/QJsonDocument>
#include <QtCore/QStringList>

using namespace srpss_module;

namespace {

PyObject *vulkan_device_create_failures(PyObject *, PyObject *args)
{
    int count = -1;
    if (!PyArg_ParseTuple(args, "|i", &count))
        return nullptr;
    if (count >= 0)
        srpss_core::setDeviceCreateFailures(count);
    QJsonObject o = srpss_core::deviceCreateFailuresJson();
    o.insert(QStringLiteral("submit_loss"), srpss_core::submitLossJson());
    return pyJson(o);
}

PyObject *vulkan_extension_list_failures(PyObject *, PyObject *args)
{
    int failures = -1;
    int incomplete = -1;
    if (!PyArg_ParseTuple(args, "|ii", &failures, &incomplete))
        return nullptr;
    srpss_core::setExtensionListFailures(failures, incomplete);
    return pyJson(srpss_core::extensionListFailuresJson());
}

PyObject *pipeline_salt(PyObject *, PyObject *args)
{
    unsigned int salt = 0;
    if (!PyArg_ParseTuple(args, "I", &salt))
        return nullptr;
    srpss_core::setPipelineSalt(salt);
    Py_RETURN_NONE;
}

// N3.2, harness: the proofs' negative controls (mesh_buffers.h), each process-wide; a key left out keeps its value.
PyObject *mesh_buffer_control(PyObject *, PyObject *args)
{
    const char *json = "";
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "s#", &json, &length))
        return nullptr;
    const QJsonObject o = QJsonDocument::fromJson(QByteArray(json, qsizetype(length))).object();
    static const QStringList keys = { QStringLiteral("hide_draw_parameters"), QStringLiteral("direct_first_instance"),
                                      QStringLiteral("recreate_streams"), QStringLiteral("skip_mesh_release"),
                                      QStringLiteral("instances_past_used"), QStringLiteral("hide_draw_indirect") };
    for (auto it = o.begin(); it != o.end(); ++it) {
        if (!keys.contains(it.key())) {
            PyErr_Format(PyExc_ValueError, "unknown control '%s' (%s)", it.key().toUtf8().constData(),
                         keys.join(QStringLiteral(", ")).toUtf8().constData());
            return nullptr;
        }
    }
    if (o.contains(QStringLiteral("hide_draw_parameters")))
        srpss_core::setHideDrawParameters(o.value(QStringLiteral("hide_draw_parameters")).toBool());
    if (o.contains(QStringLiteral("direct_first_instance")))
        srpss_core::setDirectFirstInstance(quint32(qMax(0, o.value(QStringLiteral("direct_first_instance")).toInt())));
    if (o.contains(QStringLiteral("recreate_streams")))
        srpss_core::setRecreateStreams(o.value(QStringLiteral("recreate_streams")).toBool());
    if (o.contains(QStringLiteral("skip_mesh_release")))
        srpss_core::setSkipMeshRelease(o.value(QStringLiteral("skip_mesh_release")).toBool());
    if (o.contains(QStringLiteral("instances_past_used")))
        srpss_core::setInstancesPastUsed(o.value(QStringLiteral("instances_past_used")).toBool());
    if (o.contains(QStringLiteral("hide_draw_indirect")))                   // ABI 41
        srpss_core::setHideDrawIndirect(o.value(QStringLiteral("hide_draw_indirect")).toBool());
    Py_RETURN_NONE;
}

// N3.3, harness: the proofs' negative controls (compute_passes.h), each process-wide; a key left out keeps its value.
PyObject *compute_control(PyObject *, PyObject *args)
{
    const char *json = "";
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "s#", &json, &length))
        return nullptr;
    const QJsonObject o = QJsonDocument::fromJson(QByteArray(json, qsizetype(length))).object();
    static const QStringList keys = { QStringLiteral("write_as_read"), QStringLiteral("single_pass"),
                                      QStringLiteral("trigger_every_record"), QStringLiteral("skip_storage_release"),
                                      QStringLiteral("no_float32_linear") }; // ABI 33: the faked device
    for (auto it = o.begin(); it != o.end(); ++it) {
        if (!keys.contains(it.key())) {
            PyErr_Format(PyExc_ValueError, "unknown control '%s' (%s)", it.key().toUtf8().constData(),
                         keys.join(QStringLiteral(", ")).toUtf8().constData());
            return nullptr;
        }
    }
    if (o.contains(QStringLiteral("write_as_read")))
        srpss_core::setComputeWriteAsRead(o.value(QStringLiteral("write_as_read")).toBool());
    if (o.contains(QStringLiteral("single_pass")))
        srpss_core::setComputeSinglePass(o.value(QStringLiteral("single_pass")).toBool());
    if (o.contains(QStringLiteral("trigger_every_record")))
        srpss_core::setComputeTriggerEveryRecord(o.value(QStringLiteral("trigger_every_record")).toBool());
    if (o.contains(QStringLiteral("skip_storage_release")))
        srpss_core::setSkipStorageRelease(o.value(QStringLiteral("skip_storage_release")).toBool());
    if (o.contains(QStringLiteral("no_float32_linear")))
        srpss_core::setComputeNoFloat32Linear(o.value(QStringLiteral("no_float32_linear")).toBool());
    Py_RETURN_NONE;
}

// Harness: the clamp's control (D14 point 7's negative control): sample counts taken out of every device's set.
PyObject *scene_target_control(PyObject *, PyObject *args)
{
    const char *name = nullptr;
    int value = 0;
    if (!PyArg_ParseTuple(args, "si", &name, &value))
        return nullptr;
    if (!srpss_core::setSceneTargetControl(QByteArray(name), value)) {
        PyErr_SetString(PyExc_ValueError, "unknown scene-target control or invalid value");
        return nullptr;
    }
    Py_RETURN_NONE;
}

PyObject *scene_sample_counts_control(PyObject *, PyObject *args)
{
    PyObject *removed = nullptr;
    if (!PyArg_ParseTuple(args, "O", &removed))
        return nullptr;
    QList<int> counts;
    if (!intsArgument(removed, &counts, "the removed sample counts"))
        return nullptr;
    srpss_core::setRemovedSampleCounts(counts);
    Py_RETURN_NONE;
}

// Harness: rule C for depth switched off (its negative control under synchronisation validation), or on again.
PyObject *scene_depth_prime_control(PyObject *, PyObject *args)
{
    int skip = 0;
    if (!PyArg_ParseTuple(args, "p", &skip))
        return nullptr;
    srpss_core::setSkipDepthPrime(skip != 0);
    Py_RETURN_NONE;
}

// Harness: the resolves' prime before each run switched off (audit 2, H1: its negative control under synchronisation
// validation), or on again.
PyObject *scene_resolve_prime_control(PyObject *, PyObject *args)
{
    int skip = 0;
    if (!PyArg_ParseTuple(args, "p", &skip))
        return nullptr;
    srpss_core::setSkipResolvePrime(skip != 0);
    Py_RETURN_NONE;
}

// Harness: the nearest resolve's negative control (sample 0 instead of the minimum), read when a content builds.
PyObject *scene_nearest_first_sample_control(PyObject *, PyObject *args)
{
    int firstOnly = 0;
    if (!PyArg_ParseTuple(args, "p", &firstOnly))
        return nullptr;
    srpss_core::setNearestFirstSample(firstOnly != 0);
    Py_RETURN_NONE;
}

// Harness: N3.4's (D17) negative controls by name, each on or off; False for an unknown name.
PyObject *stage_control(PyObject *, PyObject *args)
{
    const char *name = nullptr;
    PyObject *argument = nullptr;
    if (!PyArg_ParseTuple(args, "sO", &name, &argument))
        return nullptr;
    const QByteArray control(name);
    if (control == "fail_allocation" || control == "fail_build") {
        if (!PyLong_Check(argument) || PyBool_Check(argument)) {
            PyErr_Format(PyExc_TypeError, "%s requires an integer attempt (0: off)", name);
            return nullptr;
        }
        const long attempt = PyLong_AsLong(argument);
        if (attempt == -1 && PyErr_Occurred())
            return nullptr;
        const int limit = control == "fail_allocation" ? srpss_core::kMaxStageAllocationAttempts
                                                       : srpss_core::kMaxStageBuildAttempts;
        if (attempt < 0 || attempt > limit) {
            PyErr_Format(PyExc_ValueError, "%s attempt must be between 0 and %d", name, limit);
            return nullptr;
        }
        if (control == "fail_allocation")
            srpss_core::setStageAllocationFailure(int(attempt));
        else
            srpss_core::setStageBuildFailure(int(attempt));
        Py_RETURN_TRUE;
    }
    if (control == "skip_scene_passes") {     // the waste audit: the named passes draw nothing (an empty list: off)
        // The stable ABI: PySequence_Size and PySequence_GetItem (a new reference each), never the Fast macros.
        const Py_ssize_t count = PySequence_Check(argument) ? PySequence_Size(argument) : -1;
        if (count < 0) {
            if (!PyErr_Occurred())
                PyErr_SetString(PyExc_TypeError, "skip_scene_passes takes a sequence of pass names");
            return nullptr;
        }
        QList<QByteArray> passes;
        for (Py_ssize_t i = 0; i < count; ++i) {
            PyObject *item = PySequence_GetItem(argument, i);
            PyObject *bytes = item && PyUnicode_Check(item) ? PyUnicode_AsUTF8String(item) : nullptr;
            Py_XDECREF(item);
            char *text = nullptr;
            Py_ssize_t length = 0;
            if (!bytes || PyBytes_AsStringAndSize(bytes, &text, &length) < 0) {
                Py_XDECREF(bytes);
                if (!PyErr_Occurred())
                    PyErr_SetString(PyExc_TypeError, "skip_scene_passes takes a sequence of pass names");
                return nullptr;
            }
            passes.append(QByteArray(text, qsizetype(length)));
            Py_DECREF(bytes);
        }
        srpss_core::setSkippedScenePasses(passes);
        Py_RETURN_TRUE;
    }
    const int on = PyObject_IsTrue(argument); // preserve every existing boolean control's truth/error semantics
    if (on < 0)
        return nullptr;
    const bool value = on != 0;
    if (control == "skip_blend_gate")
        srpss_core::setSkipBlendGate(value);
    else if (control == "blend_formats_missing")
        srpss_core::setBlendFormatsMissing(value);
    else if (control == "sample_shading_missing")
        srpss_core::setSampleShadingMissing(value);
    else if (control == "transparency_first_sample")
        srpss_core::setTransparencyFirstSample(value);
    else if (control == "skip_bloom_prime")
        srpss_core::setSkipBloomPrime(value);
    else if (control == "bloom_same_texture")
        srpss_core::setBloomSameTexture(value);
    else if (control == "bloom_at_target_origin")
        srpss_core::setBloomAtTargetOrigin(value);
    else if (control == "scene_frame_surface")
        srpss_core::setSceneFrameSurface(value);
    else if (control == "card_triangle")
        srpss_core::setCardTriangle(value);
    else if (control == "surface_clear_draw")
        srpss_core::setSurfaceClearDraw(value);
    else if (control == "scene_clear_draw")
        srpss_core::setSceneClearDraw(value);
    else if (control == "time_scene_passes")      // N5.2h: a record's units timed one by one (gpu_timer.h)
        srpss_core::setTimeScenePasses(value);
    else if (control == "time_scene_run_parts")   // N5.2h: a scene run's opening, passes and resolves apart
        srpss_core::setTimeSceneRunParts(value);
    else if (control == "count_scene_passes")     // the waste audit: a unit's fragments and samples (Vulkan)
        srpss_core::setCountScenePasses(value);
    else if (control == "split_scene_runs")       // the waste audit: every pass a run of its own
        srpss_core::setSplitSceneRuns(value);
    else if (control == "skip_stage_release")
        srpss_core::setSkipStageRelease(value);
    else if (control == "device_without_independent_blend")
        srpss_core::setDeviceWithoutIndependentBlend(value);
    else if (control == "device_without_mesh_shader") // ABI 50 (D6 / N6.7 readiness): the extension treated as absent
        srpss_core::setDeviceWithoutMeshShader(value);
    else if (control == "device_without_upscaler_extensions") // ABI 98: as a driver older than what NGX asks for
        srpss_core::setDeviceWithoutUpscalerExtensions(value);
    else if (control == "skip_mesh_reads_ready")  // ABI 98: no barrier before what a run's mesh stages read
        srpss_core::setSkipMeshReadsReady(value);
    else if (control == "device_with_one_graphics_queue") // ABI 88: as AMD's and Intel's drivers usually offer
        srpss_core::setDeviceWithOneGraphicsQueue(value);
    else if (control == "skip_read_chain")
        srpss_core::setSkipReadChain(value);
    else if (control == "upscale_wait_ready")     // ABI 74 (P3): a request waits for NGX (a take's deterministic frames)
        srpss_core::setUpscaleWaitReady(value);
    else if (control == "upscale_lift_only")      // ABI 74 (P3): DLSS treated as unavailable (the lift's proof)
        srpss_core::setUpscaleLiftOnly(value);
    else if (control == "upscale_refuse_feature") // ABI 89: no feature and no context is made (the refusal's proof)
        srpss_core::setUpscaleRefuseFeature(value);
    else if (control == "time_defocus_draws")
        srpss_core::setTimeDefocusDraws(value);
    else if (control == "flush_defocus_draws")
        srpss_core::setFlushDefocusDraws(value);
    else if (control == "flush_defocus_before_gather")
        srpss_core::setFlushDefocusBoundary(0, value);
    else if (control == "flush_defocus_between_draws")
        srpss_core::setFlushDefocusBoundary(1, value);
    else if (control == "flush_defocus_after_sprites")
        srpss_core::setFlushDefocusBoundary(2, value);
    else if (control == "declare_defocus_external")
        srpss_core::setDeclareDefocusExternal(value);
    else if (control == "disable_defocus_compute_tracking")
        srpss_core::setDisableDefocusComputeTracking(value);
    else if (control == "skip_defocus_sprites")   // harness (19 Dec): the defocus cost split
        srpss_core::setSkipDefocusSprites(value);
    else if (control == "defocus_sprites_no_fill") // harness (19 Dec): sprites' vertices without their fill
        srpss_core::setDefocusSpritesNoFill(value);
    else if (control == "defocus_sprites_uncull") // harness (19 Dec): the sprites' instanced draw, no cull
        srpss_core::setDefocusSpritesUncull(value);
    else if (control == "resolve_every_run")    // harness (21 Dec): every run resolves all that is read (the A/B)
        srpss_core::setResolveEveryRun(value);
    else if (control == "defocus_gather_whole") // harness (21 Dec): the gather over the whole frame, no tiles
        srpss_core::setDefocusGatherWhole(value);
    else
        Py_RETURN_FALSE;
    Py_RETURN_TRUE;
}

} // namespace

PyMethodDef srpss_module::kHarnessSwitchMethods[] = {
    { "vulkan_device_create_failures", vulkan_device_create_failures, METH_VARARGS,
      "(count=-1) -> JSON str: harness (N3.6 audit 11 M2); the next count device creations fail as vkCreateDevice "
      "failing (count < 0 only reads): remaining, forced, and the submit loss injection's counts." },
    { "vulkan_extension_list_failures", vulkan_extension_list_failures, METH_VARARGS,
      "(failures=-1, incomplete=-1) -> JSON str: harness (ABI 90); the next lists of extensions (the instance's, a "
      "layer's, a device's) fail, and the next answers of one say it grew between its two calls (below 0 only reads): "
      "failures and incomplete, each with remaining and forced." },
    { "pipeline_salt", pipeline_salt, METH_VARARGS,
      "(number) -> None: ABI 92, harness: every shader module goes to the driver with this number in it (0: as it is), "
      "so no driver has seen it; recipes, keys and pictures stay." },
    { "compute_control", compute_control, METH_VARARGS,
      "compute_control(json): N3.3 harness, the compute proofs' negative controls (write_as_read, single_pass, "
      "trigger_every_record, skip_storage_release; ABI 33: no_float32_linear, a device without linear filtering of "
      "32-bit float formats)" },
    { "mesh_buffer_control", mesh_buffer_control, METH_VARARGS,
      "(controls_json) -> None: N3.2, harness: the proofs' negative controls (hide_draw_parameters, "
      "direct_first_instance, recreate_streams, skip_mesh_release, instances_past_used; ABI 41: hide_draw_indirect), "
      "process-wide." },
    { "scene_target_control", scene_target_control, METH_VARARGS,
      "(name, value) -> None: harness content_at_top, one_pixel_bucket, oversize_viewport, skip_scissor (0/1), "
      "allocation_steps (0..32; 0: all)." },
    { "scene_sample_counts_control", scene_sample_counts_control, METH_VARARGS,
      "([counts]) -> None: N3.1, harness: sample counts taken out of every device's supported set (the clamp's "
      "negative control); [] restores them." },
    { "stage_control", stage_control, METH_VARARGS,
      "(name, on) -> bool: N3.4, harness: a D17 negative control by name (skip_blend_gate, blend_formats_missing, "
      "sample_shading_missing, transparency_first_sample, skip_bloom_prime, bloom_same_texture, "
      "bloom_at_target_origin (ABI 27's control: the bloom grid and composite texel at the target's origin), "
      "scene_frame_surface (ABI 29's control: a turned card's scene anchored in the surface's frame, not the window's), "
      "skip_stage_release, "
      "skip_read_chain, time_defocus_draws, flush_defocus_draws, flush_defocus_before_gather, "
      "flush_defocus_between_draws, flush_defocus_after_sprites, declare_defocus_external, "
      "disable_defocus_compute_tracking (OpenGL; latter requires no compute passes), device_without_independent_blend, "
      "device_without_mesh_shader (ABI 50: VK_EXT_mesh_shader treated as not offered), "
      "device_without_upscaler_extensions (ABI 98: what the upscalers ask a device for treated as not offered), "
      "skip_mesh_reads_ready (ABI 98: no barrier before what a run's mesh stages read), "
      "device_with_one_graphics_queue (ABI 88: no uploads off the frame, compiles on another family's queues): read at the next device's "
      "creation; time_scene_passes (N5.2h: while the GPU timer is on, each surface's record is timed per unit as "
      "ScenePass figures in place of its whole Surface figure, read at the next frame); time_scene_run_parts (N5.2h, "
      "with time_scene_passes: a scene target's run as its opening, each pass, a mesh pass's depth-only first run and "
      "its end-of-pass resolves, read at the next record)); False for an unknown "
      "name. fail_allocation (texture/target sync) and fail_build (sampler/bindings/pipeline build or rebind) accept "
      "integer create-attempt ordinals (0: off), bounded by the stage limits." },
    { "scene_depth_prime_control", scene_depth_prime_control, METH_VARARGS,
      "(skip) -> None: N3.1, harness: the depth's rule C prime skipped (its negative control under synchronisation "
      "validation); False restores it." },
    { "scene_resolve_prime_control", scene_resolve_prime_control, METH_VARARGS,
      "(skip) -> None: N3.1 audit 2 (H1), harness: the resolves' prime before each run skipped (its negative control "
      "under synchronisation validation); False restores it." },
    { "scene_nearest_first_sample_control", scene_nearest_first_sample_control, METH_VARARGS,
      "(first_only) -> None: N3.1 (D14 point 10), harness: the nearest resolve takes sample 0 instead of the minimum "
      "(its negative control) in contents built after the call; False restores it." },
    { nullptr, nullptr, 0, nullptr }
};
