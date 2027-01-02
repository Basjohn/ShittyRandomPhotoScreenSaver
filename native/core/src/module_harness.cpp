// The module's entries that no product code calls: the checks', the tools' and the tests' (module_harness.h).
// Hosts broken or lost on purpose, the probe and the known load, counts of what lives, one rule asked without a graphics
// card, the self tests, readbacks, and the upscalers' bench.
#include "module_harness.h"
#include "module_shared.h"

#include "compute_passes.h"
#include "field_recipe.h"
#include "gl_warm.h"
#include "gpu_timer.h"
#include "job_service.h"
#include "job_service_harness.h"
#include "load_pass_harness.h"
#include "mesh_buffers.h"
#include "mesh_shader_pass.h"
#include "pipeline_cache_harness.h"
#include "pipeline_door.h"
#include "pipeline_door_harness.h"
#include "pipeline_recipe.h"
#include "post_stages.h"
#include "probe_pass_harness.h"
#include "process_counters.h"
#include "rhi_owned.h"
#include "scene_targets.h"
#include "scene_upscale.h"
#include "simulations_harness.h"
#include "stream_source.h"
#include "surfaces.h"
#include "upscalers_harness.h"
#include "vulkan_context.h"
#include "vulkan_harness.h"
#include "window_frame.h"

#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtGui/QColor>
#include <QtGui/QVulkanInstance>

#include <new>

using namespace srpss_module;

namespace {

int backdropHandleCount()
{
    return int(backdrops().live.size());
}

PyObject *process_counters(PyObject *, PyObject *)
{
    return pyJson(srpss_core::processCountersJson());
}

PyObject *vulkan_set_phase(PyObject *, PyObject *args)
{
    const char *phase = nullptr;
    if (!PyArg_ParseTuple(args, "s", &phase))
        return nullptr;
    srpss_core::vulkanSetPhase(QString::fromUtf8(phase));
    Py_RETURN_NONE;
}

PyObject *validation_message(PyObject *, PyObject *args)
{
    const char *id = nullptr;
    const char *text = nullptr;
    if (!PyArg_ParseTuple(args, "ss", &id, &text))
        return nullptr;
    return PyBool_FromLong(srpss_core::submitValidationMessage(id, text) ? 1 : 0);
}

PyObject *host_reattach(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::Host *host = hostOf(handle);
    if (!host)
        return nullptr;
    QString error;
    bool ok = false;
    Py_BEGIN_ALLOW_THREADS
    ok = host->attach(&error);
    Py_END_ALLOW_THREADS
    if (!ok)
        return runtimeError(error);
    Py_RETURN_NONE;
}

PyObject *host_detach(PyObject *, PyObject *args)
{
    long long handle = 0;
    int atFrameEdge = 0;
    if (!PyArg_ParseTuple(args, "L|p", &handle, &atFrameEdge))
        return nullptr;
    srpss_core::Host *host = hostOf(handle);
    if (!host)
        return nullptr;
    auto *hidden = dynamic_cast<srpss_core::HiddenHost *>(host);
    QString error;
    bool ok = false;
    Py_BEGIN_ALLOW_THREADS // the hidden host waits for its render thread
    // N3.6: at the frame edge is how a window host always releases; on a hidden host it is the harness's in-frame path.
    ok = (atFrameEdge && hidden) ? hidden->detachAtFrameEdge(&error) : host->detach(&error);
    Py_END_ALLOW_THREADS
    if (!ok)
        return runtimeError(error);
    Py_RETURN_NONE;
}

PyObject *raw_vulkan_counts(PyObject *, PyObject *)
{
    return pyJson(srpss_core::rawVulkanCountsJson());
}

PyObject *mesh_shader_counts(PyObject *, PyObject *)
{
    return pyJson(srpss_core::meshShaderCountsJson());
}

PyObject *host_invalidate_scene_graph(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::HiddenHost *host = hiddenOf(handle);
    if (!host)
        return nullptr;
    QString error;
    bool ok = false;
    Py_BEGIN_ALLOW_THREADS
    ok = host->invalidateSceneGraph(&error);
    Py_END_ALLOW_THREADS
    if (!ok)
        return runtimeError(error);
    Py_RETURN_NONE;
}

PyObject *host_force_device_lost(PyObject *, PyObject *args)
{
    long long handle = 0;
    int swapDevice = 1;
    if (!PyArg_ParseTuple(args, "L|p", &handle, &swapDevice))
        return nullptr;
    srpss_core::HiddenHost *host = hiddenOf(handle);
    if (!host)
        return nullptr;
    QString error;
    if (!host->forceDeviceLoss(swapDevice != 0, &error))
        return runtimeError(error);
    Py_RETURN_NONE;
}

PyObject *host_inject_device_lost(PyObject *, PyObject *args)
{
    long long handle = 0;
    int sticky = 0;
    if (!PyArg_ParseTuple(args, "L|p", &handle, &sticky))
        return nullptr;
    srpss_core::Host *host = hostOf(handle);
    if (!host)
        return nullptr;
    QString error;
    bool ok = false;
    // ABI 50 (N3.6 audit 11 M1 and M2 on Qt's threaded loop): a window host's device too, met by Qt's render loop.
    if (auto *hidden = dynamic_cast<srpss_core::HiddenHost *>(host))
        ok = hidden->injectDeviceLoss(sticky != 0, &error);
    else if (auto *window = dynamic_cast<srpss_core::WindowHost *>(host))
        ok = window->injectDeviceLoss(sticky != 0, &error);
    else
        error = QStringLiteral("host %1 takes no injected loss").arg(handle);
    if (!ok)
        return runtimeError(error);
    Py_RETURN_NONE;
}

PyObject *rhi_owned_counts(PyObject *, PyObject *)
{
    QJsonObject o;
    o.insert(QStringLiteral("live_total"), srpss_core::rhiOwnedLiveTotal());
    return pyJson(o);
}

PyObject *host_probe(PyObject *, PyObject *args)
{
    long long handle = 0;
    const char *config = "";
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "L|s#", &handle, &config, &length))
        return nullptr;
    srpss_core::Host *host = hostOf(handle);
    if (!host)
        return nullptr;
    QString error;
    if (length == 0) {
        if (!host->setProbe(nullptr, &error))
            return runtimeError(error);
        Py_RETURN_NONE;
    }
    srpss_core::ProbeConfig parsed;
    if (!srpss_core::ProbeConfig::fromJson(QByteArray(config, qsizetype(length)), &parsed, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    if (!host->setProbe(&parsed, &error))
        return runtimeError(error);
    Py_RETURN_NONE;
}

PyObject *host_probe_readback(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::Host *host = hostOf(handle);
    if (!host)
        return nullptr;
    QString error;
    if (!host->requestReadback(&error))
        return runtimeError(error);
    Py_RETURN_NONE;
}

PyObject *host_probe_result(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::Host *host = hostOf(handle);
    if (!host)
        return nullptr;
    QJsonObject facts;
    QByteArray rgba;
    int width = 0;
    int height = 0;
    qint64 frame = -1;
    if (!host->takeProbeResult(&facts, &rgba, &width, &height, &frame))
        Py_RETURN_NONE;
    PyObject *d = PyDict_New();
    put(d, "facts", pyJson(facts));
    put(d, "rgba", PyBytes_FromStringAndSize(rgba.constData(), Py_ssize_t(rgba.size())));
    put(d, "width", PyLong_FromLong(width));
    put(d, "height", PyLong_FromLong(height));
    put(d, "frame", PyLong_FromLongLong(frame));
    return d;
}

PyObject *host_load(PyObject *, PyObject *args)
{
    long long handle = 0;
    const char *config = "";
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "L|s#", &handle, &config, &length))
        return nullptr;
    srpss_core::Host *host = hostOf(handle);
    if (!host)
        return nullptr;
    QString error;
    if (length == 0) {
        if (!host->setLoad(nullptr, &error))
            return runtimeError(error);
        Py_RETURN_NONE;
    }
    srpss_core::LoadConfig parsed;
    if (!srpss_core::LoadConfig::fromJson(QByteArray(config, qsizetype(length)), &parsed, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    if (!host->setLoad(&parsed, &error))
        return runtimeError(error);
    Py_RETURN_NONE;
}

PyObject *gpu_timer_live(PyObject *, PyObject *)
{
    return pyJson(srpss_core::GpuTimer::liveJson());
}

PyObject *live_hosts(PyObject *, PyObject *)
{
    return PyLong_FromLongLong(hosts().live.size());
}

PyObject *composite_live(PyObject *, PyObject *)
{
    QJsonObject o;
    o.insert(QStringLiteral("items"), srpss_core::CompositeItem::liveItems());
    o.insert(QStringLiteral("surfaces"), srpss_core::Surface::liveSurfaces());
    o.insert(QStringLiteral("surface_resources"), srpss_core::Surface::liveResourcesTotal());
    o.insert(QStringLiteral("handles"), int(composites().live.size()));
    o.insert(QStringLiteral("window_registries"), srpss_core::WindowSurfaces::registered()); // ABI 102
    o.insert(QStringLiteral("spectrum_sources"), srpss_core::SpectrumSource::liveSources());
    o.insert(QStringLiteral("spectrum_resources"), srpss_core::spectrumContentObjects());
    o.insert(QStringLiteral("mode_sources"), srpss_core::ModeSource::liveSources());
    o.insert(QStringLiteral("mode_resources"), srpss_core::modeContentObjects());
    // N4.a: the items' textures (QRhiTextures and their bytes), the core's copies not yet uploaded, the uploads done.
    const srpss_core::ModeTextureCounts textures = srpss_core::modeTextureCounts();
    o.insert(QStringLiteral("mode_textures"), textures.textures);
    o.insert(QStringLiteral("mode_texture_bytes"), double(textures.textureBytes));
    o.insert(QStringLiteral("mode_texture_images"), textures.images);
    o.insert(QStringLiteral("mode_texture_image_bytes"), double(textures.imageBytes));
    o.insert(QStringLiteral("mode_texture_uploads"), double(textures.uploads));
    o.insert(QStringLiteral("mode_texture_chains"), double(textures.chains)); // ABI 35: the box kernel's item chains
    // N5.2h: the mode surfaces' clears at a record's first surface run (or its only clear): by the pass's own clear, or
    // by the full-triangle clearing draw (the control surface_clear_draw).
    o.insert(QStringLiteral("mode_surface_pass_clears"), double(textures.surfacePassClears));
    o.insert(QStringLiteral("mode_surface_draw_clears"), double(textures.surfaceDrawClears));
    // N5.2h: the scene targets' first runs, cleared by the pass's own clear or by their clearing draw (what
    // scenePassClearColour refuses; the control scene_clear_draw).
    o.insert(QStringLiteral("mode_scene_pass_clears"), double(textures.scenePassClears));
    o.insert(QStringLiteral("mode_scene_draw_clears"), double(textures.sceneDrawClears));
    // N5.7b: the backdrop items, their pyramids and the pyramids' QRhi objects, and the builds recorded.
    const srpss_core::BackdropCounts backdrops = srpss_core::backdropCounts();
    o.insert(QStringLiteral("backdrop_items"), backdrops.items);
    o.insert(QStringLiteral("backdrop_pyramids"), backdrops.pyramids);
    o.insert(QStringLiteral("backdrop_resources"), backdrops.resources);
    o.insert(QStringLiteral("backdrop_builds"), double(backdrops.builds));
    o.insert(QStringLiteral("backdrop_handles"), backdropHandleCount());
    // N3.1: the scene targets holding objects, their textures and bytes (every sample), the allocations and steps made,
    // and the harness's readbacks QRhi has not completed.
    const srpss_core::SceneTargetCounts scenes = srpss_core::sceneTargetCounts();
    o.insert(QStringLiteral("scene_targets"), scenes.targets);
    o.insert(QStringLiteral("scene_target_textures"), scenes.textures);
    o.insert(QStringLiteral("scene_target_bytes"), double(scenes.bytes));
    o.insert(QStringLiteral("scene_target_allocations"), double(scenes.allocations));
    o.insert(QStringLiteral("scene_target_steps"), double(scenes.steps));
    o.insert(QStringLiteral("scene_target_readbacks"), scenes.readbacksPending);
    o.insert(QStringLiteral("scene_target_depth_primes"), double(scenes.depthPrimes));
    o.insert(QStringLiteral("scene_target_resolve_primes"), double(scenes.resolvePrimes));
    o.insert(QStringLiteral("scene_target_nearest_resolves"), double(scenes.nearestResolves));
    o.insert(QStringLiteral("scene_target_resolves_spared"), double(scenes.resolvesSpared)); // ABI 82
    o.insert(QStringLiteral("scene_target_mips"), double(scenes.generatedMips)); // ABI 33: self-mipped chains made
    o.insert(QStringLiteral("scene_cube_face_runs"), double(scenes.cubeFaceRuns));        // ABI 42 (N5.6)
    o.insert(QStringLiteral("scene_cube_prefilters"), double(scenes.cubePrefilters));
    o.insert(QStringLiteral("scene_cube_level_copies"), double(scenes.cubeLevelCopies));
    // N3.2 (D15): the meshes (resident buffers, bytes, the core's copies, uploads), the streams and arenas (buffers,
    // bytes, writes), every buffer created (the no-allocation proof), and the indirect and batched draws recorded.
    const srpss_core::MeshBufferCounts mb = srpss_core::meshBufferCounts();
    o.insert(QStringLiteral("mesh_buffers_meshes"), mb.meshes);
    o.insert(QStringLiteral("mesh_buffers_mesh_bytes"), double(mb.meshBytes));
    o.insert(QStringLiteral("mesh_buffers_mesh_images"), mb.meshImages);
    o.insert(QStringLiteral("mesh_buffers_mesh_image_bytes"), double(mb.meshImageBytes));
    o.insert(QStringLiteral("mesh_buffers_mesh_uploads"), double(mb.meshUploads));
    o.insert(QStringLiteral("mesh_buffers_streams"), mb.streams);
    o.insert(QStringLiteral("mesh_buffers_stream_bytes"), double(mb.streamBytes));
    o.insert(QStringLiteral("mesh_buffers_stream_writes"), double(mb.streamWrites));
    o.insert(QStringLiteral("mesh_buffers_stream_bytes_written"), double(mb.streamBytesWritten));
    o.insert(QStringLiteral("mesh_buffers_arenas"), mb.arenas);
    o.insert(QStringLiteral("mesh_buffers_arena_bytes"), double(mb.arenaBytes));
    o.insert(QStringLiteral("mesh_buffers_arena_writes"), double(mb.arenaWrites));
    o.insert(QStringLiteral("mesh_buffers_buffers_created"), double(mb.buffersCreated));
    o.insert(QStringLiteral("mesh_buffers_indirect_draws"), double(mb.indirectDraws));
    o.insert(QStringLiteral("mesh_buffers_batched_indirect"), double(mb.batchedIndirect));
    o.insert(QStringLiteral("mesh_buffers_batched_loop"), double(mb.batchedLoop));
    o.insert(QStringLiteral("mesh_buffers_records_timed"), double(mb.recordsTimed));
    o.insert(QStringLiteral("mesh_buffers_record_ns"), double(mb.recordNs));
    o.insert(QStringLiteral("mesh_buffers_stream_write_ns"), double(mb.streamWriteNs));
    o.insert(QStringLiteral("mesh_buffers_pack_ns"), double(mb.packNs));
    o.insert(QStringLiteral("mesh_buffers_pack_values_ns"), double(mb.packValuesNs));
    o.insert(QStringLiteral("mesh_buffers_draws_refused"), double(mb.drawsRefused)); // audit 4 H2, M1
    o.insert(QStringLiteral("mode_entries_skipped"), double(mb.entriesSkipped));   // ABI 42 (N5.6)
    o.insert(QStringLiteral("mode_persistent_runs_kept"), double(mb.persistentKept));       // ABI 60 (8.W)
    o.insert(QStringLiteral("mode_empty_runs"), double(mb.emptyRuns));                      // ABI 82
    o.insert(QStringLiteral("mode_persistent_runs_redrawn"), double(mb.persistentRedrawn)); // ABI 60
    // N3.3 (D16): the storage (resident buffers and images, bytes), the dispatches and compute passes recorded, the
    // entries a drawn record did not dispatch, the edge kernels, every object created (flat at rest), the states found
    // lost and the harness's readbacks in flight.
    const srpss_core::ComputeCounts cc = srpss_core::computeCounts();
    o.insert(QStringLiteral("compute_buffers"), cc.buffers);
    o.insert(QStringLiteral("compute_buffer_bytes"), double(cc.bufferBytes));
    o.insert(QStringLiteral("compute_images"), cc.images);
    o.insert(QStringLiteral("compute_image_bytes"), double(cc.imageBytes));
    o.insert(QStringLiteral("compute_dispatches"), double(cc.dispatches));
    o.insert(QStringLiteral("compute_passes"), double(cc.computePasses));
    o.insert(QStringLiteral("compute_skipped"), double(cc.skipped));
    o.insert(QStringLiteral("compute_geometry_holds"), double(cc.geometryHolds));   // ABI 46 (N5.6)
    o.insert(QStringLiteral("compute_clears"), double(cc.clears));
    o.insert(QStringLiteral("compute_copies"), double(cc.copies));
    o.insert(QStringLiteral("compute_image_zero_uploads"), double(cc.imageZeroUploads));
    o.insert(QStringLiteral("compute_objects_created"), double(cc.objectsCreated));
    o.insert(QStringLiteral("compute_states_lost"), double(cc.statesLost));
    o.insert(QStringLiteral("compute_readbacks"), cc.readbacksPending);
    // ABI 42 (D3): the geometry residencies (one key a family at rest, two during a swap, zero after teardown), the
    // uploads (one a key), the keys failed (each logged once), the residencies released, the records that waited
    // with no key resident, and the arenas mapped with their reads found and torn.
    o.insert(QStringLiteral("geometry_resident"), cc.geometryResident);
    o.insert(QStringLiteral("geometry_uploads"), double(cc.geometryUploads));
    o.insert(QStringLiteral("geometry_failed"), double(cc.geometryFailed));
    o.insert(QStringLiteral("geometry_released"), double(cc.geometryReleased));
    o.insert(QStringLiteral("geometry_waits"), double(cc.geometryWaits));
    o.insert(QStringLiteral("geometry_arenas"), srpss_core::GeometryArena::liveArenas());
    o.insert(QStringLiteral("geometry_reads_found"), double(srpss_core::GeometryArena::readsFound()));
    o.insert(QStringLiteral("geometry_reads_torn"), double(srpss_core::GeometryArena::readsTorn()));
    // ABI 42 (N5.6): the check entry's one-shot readbacks (about 1 KB once per program build: flat over a steady
    // minute), their bytes, and the reports taken (each once, never waited on).
    o.insert(QStringLiteral("check_readbacks"), double(cc.checkReadbacks));
    o.insert(QStringLiteral("check_readback_bytes"), double(cc.checkReadbackBytes));
    o.insert(QStringLiteral("check_reports"), double(cc.checkReports));
    // N3.4 (D17): the stages' objects (bloom chains, defocus read levels, their textures, bytes and pipelines), every
    // object a stage made (flat at rest), the records of each stage, the generated mips, the transparency fallbacks
    // noted and what the skipped-release control left behind.
    const srpss_core::StageCounts sc = srpss_core::stageCounts();
    o.insert(QStringLiteral("stage_bloom_chains"), sc.bloomChains);
    o.insert(QStringLiteral("stage_defocus_steps"), sc.defocusSteps);
    o.insert(QStringLiteral("stage_textures"), sc.textures);
    o.insert(QStringLiteral("stage_bytes"), double(sc.bytes));
    o.insert(QStringLiteral("stage_pipelines"), sc.pipelines);
    o.insert(QStringLiteral("stage_build_failures"), double(sc.buildFailures));
    o.insert(QStringLiteral("stage_rebind_failures"), double(sc.rebindFailures));
    o.insert(QStringLiteral("stage_objects_created"), double(sc.objectsCreated));
    o.insert(QStringLiteral("stage_bloom_records"), double(sc.bloomRecords));
    o.insert(QStringLiteral("stage_defocus_records"), double(sc.defocusRecords));
    o.insert(QStringLiteral("stage_transparency_resolves"), double(sc.transparencyResolves));
    o.insert(QStringLiteral("stage_generated_mips"), double(sc.generatedMips));
    o.insert(QStringLiteral("stage_environments"), sc.environments);                   // N5.2c
    o.insert(QStringLiteral("stage_environment_copies"), double(sc.environmentCopies));
    o.insert(QStringLiteral("stage_fallbacks"), double(sc.fallbacks));
    o.insert(QStringLiteral("stage_left_behind"), sc.leftBehind);
    o.insert(QStringLiteral("stage_records_timed"), double(sc.recordsTimed));
    o.insert(QStringLiteral("stage_record_ns"), double(sc.recordNs));
    return pyJson(o);
}

PyObject *composite_spectrum_head(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::SpectrumSource *source = spectrumOf(handle);
    if (!source)
        return nullptr;
    srpss_core::SlotHead head;
    if (!source->readHead(&head))
        Py_RETURN_NONE;
    return slotHeadDict(head);
}

PyObject *composite_spectrum_state(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::SpectrumSource *source = spectrumOf(handle);
    if (!source)
        return nullptr;
    return pyJson(source->stateJson());
}

PyObject *composite_spectrum_wait_paused(PyObject *, PyObject *args)
{
    long long handle = 0;
    int timeoutMs = 0;
    if (!PyArg_ParseTuple(args, "Li", &handle, &timeoutMs))
        return nullptr;
    if (!spectrumOf(handle))
        return nullptr;
    // A shared owner for the wait (audit N29 L8): a composite destroyed from another thread meanwhile cannot free the
    // source under it; its last owner may then be this thread, where no read is in progress.
    std::shared_ptr<srpss_core::SpectrumSource> source = compositeOf(handle)->spectrumShared();
    bool paused = false;
    Py_BEGIN_ALLOW_THREADS
    paused = source->waitPaused(timeoutMs);
    Py_END_ALLOW_THREADS
    return PyBool_FromLong(paused ? 1 : 0);
}

PyObject *composite_spectrum_resume(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::SpectrumSource *source = spectrumOf(handle);
    if (!source)
        return nullptr;
    source->resume();
    Py_RETURN_NONE;
}

PyObject *spectrum_block(PyObject *, PyObject *args)
{
    const char *record = nullptr;
    Py_ssize_t recordLength = 0;
    const char *config = "";
    Py_ssize_t length = 0;
    PyObject *pack = nullptr;
    const char *settingsJson = "";
    Py_ssize_t settingsLength = 0;
    if (!PyArg_ParseTuple(args, "y#s#Os#", &record, &recordLength, &config, &length, &pack, &settingsJson,
                          &settingsLength))
        return nullptr;
    srpss_core::SpectrumPresentation presentation;
    QString error;
    if (!srpss_core::SpectrumPresentation::fromJson(QByteArray(config, qsizetype(length)), &presentation, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    QByteArray qsb;
    QJsonObject settings;
    if (!packArgument(pack, &qsb) || !settingsArgument(settingsJson, settingsLength, &settings))
        return nullptr;
    srpss_core::SpectrumProgram program;
    if (!srpss_core::SpectrumProgram::fromPack(qsb, &program, &error) || !program.setSettings(settings, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    QByteArray block;
    srpss_core::SpectrumFacts drawnFacts;
    QString reason;
    const bool drawn = srpss_core::spectrumBlock(QByteArray(record, qsizetype(recordLength)), presentation, program,
                                                 &block, &drawnFacts, &reason);
    QJsonObject facts = drawnFacts.toJson();
    facts.insert(QStringLiteral("reason"), reason);
    PyObject *bytes = nullptr;
    if (drawn) {
        bytes = PyBytes_FromStringAndSize(block.constData(), Py_ssize_t(block.size()));
    } else {
        Py_INCREF(Py_None);
        bytes = Py_None;
    }
    PyObject *result = Py_BuildValue("(NN)", bytes, pyJson(facts));
    return result;
}

PyObject *spectrum_block_layout(PyObject *, PyObject *args)
{
    PyObject *pack = Py_None;
    if (!PyArg_ParseTuple(args, "|O", &pack))
        return nullptr;
    QByteArray qsb;
    if (!packArgument(pack, &qsb))
        return nullptr;
    srpss_core::SpectrumProgram program;
    QString error;
    if (!srpss_core::SpectrumProgram::fromPack(qsb, &program, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    QJsonObject layout = program.layout.toJson();
    QJsonArray frame;
    for (const char *const *name = srpss_core::kSpectrumFrameMembers; *name; ++name)
        frame.append(QString::fromLatin1(*name));
    layout.insert(QStringLiteral("frame_members"), frame);
    return pyJson(layout);
}

// ABI 43, GPU-free: a recipe's admission against its packs' reflection, as JSON.
PyObject *field_recipe_check(PyObject *, PyObject *args)
{
    const char *json = "";
    Py_ssize_t length = 0;
    PyObject *packs = nullptr;
    PyObject *blocks = nullptr;
    if (!PyArg_ParseTuple(args, "s#OO", &json, &length, &packs, &blocks))
        return nullptr;
    QList<QByteArray> packList;
    QList<QByteArray> blockList;
    if (!bytesList(packs, "a field recipe's packs", &packList) || !bytesList(blocks, "a field recipe's blocks",
                                                                             &blockList))
        return nullptr;
    const QByteArray out = srpss_core::fieldRecipeCheckJson(QByteArray(json, qsizetype(length)), packList, blockList);
    return PyUnicode_FromStringAndSize(out.constData(), Py_ssize_t(out.size()));
}

PyObject *field_counts(PyObject *, PyObject *)
{
    const QByteArray out = QJsonDocument(srpss_core::fieldCountsJson()).toJson(QJsonDocument::Compact);
    return PyUnicode_FromStringAndSize(out.constData(), Py_ssize_t(out.size()));
}

// Audit N38 M1, GPU-free: a window's frame count with two drivers' edges in one frame (a second host on the window, or
// one detached and not yet released), as WindowSurfaces counts them: frame 1 (two edges), frame 2 (two edges).
PyObject *window_edges_self_test(PyObject *, PyObject *)
{
    srpss_core::WindowSurfaces surfaces;
    QJsonArray edges;
    edges.append(double(surfaces.noteEdge())); // frame 1, the first driver
    edges.append(double(surfaces.noteEdge())); // frame 1, the second driver
    surfaces.frameRendered();                  // the window's afterRendering
    edges.append(double(surfaces.noteEdge())); // frame 2
    edges.append(double(surfaces.noteEdge()));
    surfaces.frameRendered();
    QJsonObject o;
    o.insert(QStringLiteral("edges"), edges);
    o.insert(QStringLiteral("total"), double(surfaces.edges()));
    return pyJson(o);
}

// R-223, GPU-free: the GPU timer's ring over `frames` edges whose results arrive `lag` edges late (< 0: never), with or
// without abandoning a slot unread for longer than the ring; ABI 91: with Vulkan's fence, and read from any edge.
PyObject *gpu_timer_ring_simulation(PyObject *, PyObject *args)
{
    int ring = 0, frames = 0, lag = 0, abandon = 1, framesInFlight = 0, readEdges = 0;
    if (!PyArg_ParseTuple(args, "iiip|ii", &ring, &frames, &lag, &abandon, &framesInFlight, &readEdges))
        return nullptr;
    const srpss_core::GpuRingSimulation s =
        srpss_core::simulateGpuRing(ring, frames, lag, abandon != 0, framesInFlight, readEdges);
    QJsonObject o;
    o.insert(QStringLiteral("timed"), s.timed);
    o.insert(QStringLiteral("results"), s.results);
    o.insert(QStringLiteral("stale"), s.stale);
    o.insert(QStringLiteral("busy"), s.busy);
    o.insert(QStringLiteral("abandoned"), s.abandoned);
    o.insert(QStringLiteral("ring_frames"), srpss_core::GpuTimer::kRingFrames);
    return pyJson(o);
}

PyObject *content_latch_simulation(PyObject *, PyObject *args)
{
    int recordsPerSecond = 0, seconds = 0;
    double failsFor = -1.0;
    if (!PyArg_ParseTuple(args, "iid", &recordsPerSecond, &seconds, &failsFor))
        return nullptr;
    return pyJson(srpss_core::latchSimulationJson(recordsPerSecond, seconds, failsFor));
}

PyObject *job_service_self_test(PyObject *, PyObject *args)
{
    const char *script = nullptr;
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "s#", &script, &length))
        return nullptr;
    const QByteArray scriptJson(script, qsizetype(length));
    QByteArray result;
    Py_BEGIN_ALLOW_THREADS
    result = srpss_core::jobServiceSelfTestJson(scriptJson);
    Py_END_ALLOW_THREADS
    return pyJson(result);
}

PyObject *pipeline_cache_self_test(PyObject *, PyObject *args)
{
    const char *directory = nullptr;
    if (!PyArg_ParseTuple(args, "s", &directory))
        return nullptr;
    const QString dir = QString::fromUtf8(directory);
    QByteArray result;
    Py_BEGIN_ALLOW_THREADS // its two writer threads replace the file while it reads
    result = srpss_core::pipelineCacheSelfTestJson(dir);
    Py_END_ALLOW_THREADS
    return pyJson(result);
}

PyObject *pipelines_state(PyObject *, PyObject *)
{
    return pyJson(srpss_core::pipelineDoorJson());
}

PyObject *pipeline_door_self_test(PyObject *, PyObject *args)
{
    unsigned int salt = 0;
    if (!PyArg_ParseTuple(args, "I", &salt))
        return nullptr;
    return pyJson(srpss_core::pipelineDoorSelfTestJson(salt));
}

PyObject *shader_code_name(PyObject *, PyObject *args)
{
    const char *data = nullptr;
    Py_ssize_t size = 0;
    if (!PyArg_ParseTuple(args, "y#", &data, &size))
        return nullptr;
    return pyStr(QString::fromLatin1(srpss_core::packCodeName(QByteArray(data, qsizetype(size))).toHex()));
}

PyObject *gl_shader_warm_state(PyObject *, PyObject *args)
{
    int withLog = 0;
    if (!PyArg_ParseTuple(args, "|p", &withLog))
        return nullptr;
    return pyJson(srpss_core::glWarmStateJson(withLog != 0));
}

PyObject *gl_shader_warm_stop(PyObject *, PyObject *)
{
    bool stopped = false;
    Py_BEGIN_ALLOW_THREADS // the set being linked finishes
    stopped = srpss_core::glWarmStop();
    Py_END_ALLOW_THREADS
    if (!stopped) {
        PyErr_SetString(PyExc_RuntimeError, "gl_shader_warm_stop is called from the GUI thread");
        return nullptr;
    }
    Py_RETURN_NONE;
}

// GPU-free: D15 point 3's arena layout (offsets, size) for block sizes at an alignment.
PyObject *mesh_buffer_arena_layout(PyObject *, PyObject *args)
{
    PyObject *sizes = nullptr;
    int alignment = 1;
    if (!PyArg_ParseTuple(args, "Oi", &sizes, &alignment))
        return nullptr;
    QList<int> values;
    if (!intsArgument(sizes, &values, "the block sizes"))
        return nullptr;
    QList<quint32> list;
    for (const int v : values)
        list.append(quint32(qMax(0, v)));
    const srpss_core::ArenaLayout layout = srpss_core::arenaLayout(list, alignment);
    PyObject *offsets = PyList_New(Py_ssize_t(layout.offsets.size()));
    if (!offsets)
        return nullptr;
    for (qsizetype k = 0; k < layout.offsets.size(); ++k)
        PyList_SetItem(offsets, Py_ssize_t(k), PyLong_FromUnsignedLong(layout.offsets.at(k)));
    return Py_BuildValue("(Nk)", offsets, (unsigned long)layout.size);
}

// N3.2: a device's facts (the core's Vulkan device's limits and draw features), by its VkDevice handle.
PyObject *vulkan_device_facts(PyObject *, PyObject *args)
{
    unsigned long long device = 0;
    if (!PyArg_ParseTuple(args, "K", &device))
        return nullptr;
    return pyJson(srpss_core::vulkanDeviceFacts(quint64(device)));
}

// The upscalers (19 Dec; upscalers.h): on a device the core created (its VkDevice handle), whether DLSS and FSR are
// built in and available, NGX's and FFX's runtimes looked for in module_dir (the module's own folder).
PyObject *upscaler_facts(PyObject *, PyObject *args)
{
    unsigned long long device = 0;
    const char *moduleDir = "";
    if (!PyArg_ParseTuple(args, "Ks", &device, &moduleDir))
        return nullptr;
    const QJsonObject facts = srpss_core::vulkanDeviceFacts(quint64(device));
    const quint64 physical = facts.value(QStringLiteral("physical_device_handle")).toString().toULongLong();
    QVulkanInstance *instance = srpss_core::processVulkanInstance();
    if (!instance || !physical || !device) {
        return pyJson(QJsonObject { { QStringLiteral("error"),
                                      QStringLiteral("no Vulkan device of the core's with that handle") } });
    }
    return pyJson(srpss_core::upscalerFacts(
        quint64(reinterpret_cast<quintptr>(instance->vkInstance())), physical, quint64(device),
        reinterpret_cast<void *>(instance->getInstanceProcAddr("vkGetInstanceProcAddr")),
        reinterpret_cast<void *>(instance->getInstanceProcAddr("vkGetDeviceProcAddr")),
        QString::fromUtf8(moduleDir)));
}

// ABI 89, harness: the upscale step's rule alone (scene_upscale.h UpscaleRule), no GPU and no device.
PyObject *upscale_steps(PyObject *, PyObject *args)
{
    const char *json = "";
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "s#", &json, &length))
        return nullptr;
    const QJsonDocument document = QJsonDocument::fromJson(QByteArray(json, qsizetype(length)));
    if (!document.isArray()) {
        PyErr_SetString(PyExc_ValueError, "upscale_steps: a JSON list of records");
        return nullptr;
    }
    return pyJson(QJsonDocument(srpss_core::upscaleSteps(document.array())).toJson(QJsonDocument::Compact));
}

// The upscalers' GPU bench (19 Dec; upscalers.h): on a core device (its VkDevice handle), every built-in upscaler at
// every quality mode upscaling synthetic inputs to width x height, the evaluate GPU-timed over `frames` evaluations.
// On the device's job queue when it has one (index 1 of Qt's family), else Qt's: a harness on an idle hidden host.
PyObject *upscaler_benchmark(PyObject *, PyObject *args)
{
    unsigned long long device = 0;
    int width = 3840;
    int height = 2160;
    int frames = 96;
    const char *model = "";
    if (!PyArg_ParseTuple(args, "K|iiis", &device, &width, &height, &frames, &model))
        return nullptr;
    if (model[0] && (model[0] < 'a' || model[0] > 'z' || model[1])) {
        PyErr_SetString(PyExc_ValueError, "upscaler_benchmark: the model is a letter, a to z");
        return nullptr;
    }
    const QJsonObject facts = srpss_core::vulkanDeviceFacts(quint64(device));
    const quint64 physical = facts.value(QStringLiteral("physical_device_handle")).toString().toULongLong();
    const auto family = quint32(facts.value(QStringLiteral("queue_family")).toInt(-1));
    const int queues = facts.value(QStringLiteral("queue_count")).toInt(1);
    QVulkanInstance *instance = srpss_core::processVulkanInstance();
    if (!instance || !physical || !device || !facts.contains(QStringLiteral("queue_family"))) {
        return pyJson(QJsonObject { { QStringLiteral("error"),
                                      QStringLiteral("no Vulkan device of the core's with that handle") } });
    }
    const quint64 vkInstance = quint64(reinterpret_cast<quintptr>(instance->vkInstance()));
    void *gipa = reinterpret_cast<void *>(instance->getInstanceProcAddr("vkGetInstanceProcAddr"));
    void *gdpa = reinterpret_cast<void *>(instance->getInstanceProcAddr("vkGetDeviceProcAddr"));
    QJsonObject result;
    Py_BEGIN_ALLOW_THREADS
    result = srpss_core::upscalerBenchmark(vkInstance, physical, quint64(device), gipa, gdpa, family,
                                           queues > 1 ? 1u : 0u, width, height, frames,
                                           model[0] ? model[0] - 'a' + 1 : 0);
    Py_END_ALLOW_THREADS
    return pyJson(result);
}

PyObject *mode_core_members(PyObject *, PyObject *)
{
    QJsonArray rows;
    for (int i = 0; i < srpss_core::kModeCoreMemberCount; ++i) {
        const srpss_core::ModeCoreMember &member = srpss_core::kModeCoreMembers[i];
        rows.append(QJsonArray { QLatin1String(member.name), member.components, member.fromCard });
    }
    QJsonObject o;
    o.insert(QStringLiteral("members"), rows);
    return pyJson(o);
}

PyObject *mode_core_values(PyObject *, PyObject *args)
{
    const char *name = nullptr;
    const char *cardJson = nullptr;
    Py_ssize_t cardLength = 0;
    int targetWidth = 0;
    int targetHeight = 0;
    if (!PyArg_ParseTuple(args, "ss#(ii)", &name, &cardJson, &cardLength, &targetWidth, &targetHeight))
        return nullptr;
    srpss_core::ModeCard card;
    if (!cardArgument(cardJson, cardLength, &card))
        return nullptr;
    double values[16];
    int count = 0;
    if (!srpss_core::modeCoreValues(QByteArray(name), card, QSize(targetWidth, targetHeight), values, &count)) {
        PyErr_Format(PyExc_KeyError, "'%s' is not a core member the core fills", name);
        return nullptr;
    }
    PyObject *list = PyList_New(count);
    if (!list)
        return nullptr;
    for (int i = 0; i < count; ++i)
        PyList_SetItem(list, i, PyFloat_FromDouble(values[i]));
    return list;
}

PyObject *composite_mode_head(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::ModeSource *source = modeOf(handle);
    if (!source)
        return nullptr;
    srpss_core::SlotHead head;
    if (!source->readHead(&head))
        Py_RETURN_NONE;
    return slotHeadDict(head);
}

// Explicit per-mode diagnostic policy only: the next normal record owns preparation and drawing. No frame request.
PyObject *composite_mode_diagnostic_warm_all(PyObject *, PyObject *args)
{
    long long handle = 0;
    int enabled = 0;
    if (!PyArg_ParseTuple(args, "Lp", &handle, &enabled))
        return nullptr;
    srpss_core::ModeSource *source = modeOf(handle);
    if (!source)
        return nullptr;
    source->setDiagnosticWarmAll(enabled != 0);
    Py_RETURN_NONE;
}

// Harness: a readback of every scene target's readable texture at the next record.
PyObject *composite_mode_target_read(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::ModeSource *source = modeOf(handle);
    if (!source)
        return nullptr;
    source->requestTargetRead();
    compositeOf(handle)->update();
    Py_RETURN_NONE;
}

// Harness: the readback's pixels once QRhi completed it (None before), each {"name", "size", "content", "format",
// "samples", "level", "data"} (rows in the texture's memory order: the image's top first).
PyObject *composite_mode_target_pixels(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::ModeSource *source = modeOf(handle);
    if (!source)
        return nullptr;
    QList<srpss_core::SceneTargetPixels> pixels;
    if (!source->takeTargetPixels(&pixels))
        Py_RETURN_NONE;
    PyObject *list = PyList_New(0);
    if (!list)
        return nullptr;
    for (const srpss_core::SceneTargetPixels &p : pixels) {
        PyObject *d = PyDict_New();
        if (!d) {
            Py_DECREF(list);
            return nullptr;
        }
        put(d, "name", pyStr(p.name));
        put(d, "size", Py_BuildValue("(ii)", p.size.width(), p.size.height()));
        put(d, "content", Py_BuildValue("(ii)", p.content.width(), p.content.height()));
        put(d, "format", pyStr(p.format));
        put(d, "samples", PyLong_FromLong(p.samples));
        put(d, "level", PyLong_FromLong(p.level)); // N3.4: a mipped target's level ("<name>@<level>" past 0)
        put(d, "data", PyBytes_FromStringAndSize(p.data.constData(), Py_ssize_t(p.data.size())));
        if (PyList_Append(list, d) < 0) {
            Py_DECREF(d);
            Py_DECREF(list);
            return nullptr;
        }
        Py_DECREF(d);
    }
    return list;
}

// Harness: a readback of every storage buffer and image at the next record (it dispatches nothing).
PyObject *composite_mode_storage_read(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::ModeSource *source = modeOf(handle);
    if (!source)
        return nullptr;
    source->requestStorageRead();
    compositeOf(handle)->update();
    Py_RETURN_NONE;
}

// Harness: the storage readback once QRhi completed it (None before), each {"name", "kind", "format", "size", "data"}
// (a buffer's bytes; an image's texels as stored, rows top first, slices in order).
PyObject *composite_mode_storage_data(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::ModeSource *source = modeOf(handle);
    if (!source)
        return nullptr;
    QList<srpss_core::StoragePixels> items;
    if (!source->takeStoragePixels(&items))
        Py_RETURN_NONE;
    PyObject *list = PyList_New(0);
    if (!list)
        return nullptr;
    for (const srpss_core::StoragePixels &p : items) {
        PyObject *d = PyDict_New();
        if (!d) {
            Py_DECREF(list);
            return nullptr;
        }
        put(d, "name", pyStr(p.name));
        put(d, "kind", pyStr(p.kind));
        put(d, "format", pyStr(p.format));
        put(d, "size", Py_BuildValue("(iii)", p.size[0], p.size[1], p.size[2]));
        put(d, "data", PyBytes_FromStringAndSize(p.data.constData(), Py_ssize_t(p.data.size())));
        if (PyList_Append(list, d) < 0) {
            Py_DECREF(d);
            Py_DECREF(list);
            return nullptr;
        }
        Py_DECREF(d);
    }
    return list;
}

// GPU-free: D14 point 2's allocation rule, ((w, h), reason) for a current allocation ((0, 0): none) and a needed size;
// `anchored`: an anchored scene's surface-sized target's rule in its place (ABI 101).
PyObject *scene_target_next_allocation(PyObject *, PyObject *args)
{
    int cw = 0, ch = 0, nw = 0, nh = 0, anchored = 0;
    if (!PyArg_ParseTuple(args, "(ii)(ii)|p", &cw, &ch, &nw, &nh, &anchored))
        return nullptr;
    QString reason;
    const QSize current(cw, ch), needed(nw, nh);
    const QSize next = anchored ? srpss_core::anchoredAllocation(current, needed, &reason)
                                : srpss_core::nextAllocation(current, needed, &reason);
    return Py_BuildValue("((ii)N)", next.width(), next.height(), pyStr(reason));
}

// GPU-free: D14 point 2's content viewport (QRhi's x, y from the framebuffer's bottom-left, w, h).
PyObject *scene_target_viewport(PyObject *, PyObject *args)
{
    int yUp = 0, aw = 0, ah = 0, cw = 0, ch = 0;
    if (!PyArg_ParseTuple(args, "p(ii)(ii)", &yUp, &aw, &ah, &cw, &ch))
        return nullptr;
    const QRect v = srpss_core::contentViewport(yUp != 0, QSize(aw, ah), QSize(cw, ch));
    return Py_BuildValue("(iiii)", v.x(), v.y(), v.width(), v.height());
}

// GPU-free: D14 point 7's clamp.
PyObject *scene_target_clamp(PyObject *, PyObject *args)
{
    PyObject *supported = nullptr;
    int requested = 1;
    if (!PyArg_ParseTuple(args, "Oi", &supported, &requested))
        return nullptr;
    QList<int> counts;
    if (!intsArgument(supported, &counts, "the supported sample counts"))
        return nullptr;
    return PyLong_FromLong(srpss_core::clampSamples(counts, requested));
}

// N5.2h (audit): the pure pass-clear rule (scenePassClearColour, GPU-free) for each scene target a program declares,
// at `samples` (the effective count) or, when it is 0, at each declaration's own request; Vulkan's rule, or OpenGL's.
PyObject *scene_target_pass_clear(PyObject *, PyObject *args)
{
    const char *json = "";
    Py_ssize_t length = 0;
    PyObject *packs = nullptr;
    int samples = 0;
    int opengl = 0;
    if (!PyArg_ParseTuple(args, "s#O|ip", &json, &length, &packs, &samples, &opengl))
        return nullptr;
    srpss_core::ModeProgram program;
    if (!programArgument(json, length, packs, &program))
        return nullptr;
    QJsonObject out;
    for (const srpss_core::TargetDeclaration &decl : program.targets) {
        QColor colour;
        if (srpss_core::scenePassClearColour(decl, samples > 0 ? samples : decl.samples, !opengl, &colour))
            out.insert(QString::fromLatin1(decl.name),
                       QJsonArray { double(colour.redF()), double(colour.greenF()), double(colour.blueF()),
                                    double(colour.alphaF()) });
        else
            out.insert(QString::fromLatin1(decl.name), QJsonValue::Null);
    }
    return pyJson(out);
}

// GPU-free diagnostic preparation only. No QObject, render resource, global registry or Python reference is retained.
// A capsule owns its parsed schema and reflected program until the last Python reference goes away. Calls keep the
// GIL and read these values through const references; every changing input and output remains local to the call.
constexpr char kPreparedModeBlocksCapsule[] = "srpss.native.prepared_mode_blocks.v1";

struct PreparedModeBlocks
{
    PreparedModeBlocks(const QSharedPointer<const srpss_core::RuntimeSchema> &schemaIn,
                       const srpss_core::ModeProgram &programIn) : schema(schemaIn), program(programIn) {}

    const QSharedPointer<const srpss_core::RuntimeSchema> schema;
    const srpss_core::ModeProgram program;
};

void preparedModeBlocksDelete(PyObject *capsule)
{
    PyObject *type = nullptr, *value = nullptr, *traceback = nullptr;
    PyErr_Fetch(&type, &value, &traceback);
    delete static_cast<PreparedModeBlocks *>(PyCapsule_GetPointer(capsule, kPreparedModeBlocksCapsule));
    PyErr_Restore(type, value, traceback);
}

bool modeBlocksCorrection(PyObject *argument, float *correction)
{
    if (!argument || argument == Py_None)
        return true;
    // The limited API's function forms, as the other sequence arguments here.
    if (!PySequence_Check(argument) || PySequence_Size(argument) != 16) {
        PyErr_SetString(PyExc_ValueError, "a clip correction is 16 numbers (column-major)");
        return false;
    }
    for (Py_ssize_t k = 0; k < 16; ++k) {
        PyObject *item = PySequence_GetItem(argument, k); // a new reference
        if (!item)
            return false;
        const double number = PyFloat_AsDouble(item);
        Py_DECREF(item);
        if (PyErr_Occurred())
            return false;
        correction[k] = float(number);
    }
    return true;
}

// Both diagnostic entry points use the same admission, production packing and result conversion. Facts are optional:
// the prepared caller requests them on its first successful input, then reuses their invariant source attribution.
PyObject *modeBlocksResult(const srpss_core::RuntimeSchema &schema, const srpss_core::ModeProgram &program,
                           const char *settingsJson, Py_ssize_t settingsLength, const char *record,
                           Py_ssize_t recordLength, const char *cardJson, Py_ssize_t cardLength,
                           int targetWidth, int targetHeight, const float *correction, bool withFacts)
{
    QJsonObject settings;
    srpss_core::ModeCard card;
    if (!settingsArgument(settingsJson, settingsLength, &settings)
        || (cardJson && !cardArgument(cardJson, cardLength, &card)))
        return nullptr;
    QList<QByteArray> blocks;
    QJsonObject facts;
    QString reason;
    if (!srpss_core::modeBlocks(schema, program, settings, card, QSize(targetWidth, targetHeight),
                                QByteArray(record, qsizetype(recordLength)), &blocks, withFacts ? &facts : nullptr,
                                &reason, correction)) {
        PyErr_SetString(PyExc_ValueError, reason.toUtf8().constData());
        return nullptr;
    }
    PyObject *list = PyList_New(0);
    if (!list)
        return nullptr;
    for (const QByteArray &block : blocks) {
        PyObject *bytes = PyBytes_FromStringAndSize(block.constData(), Py_ssize_t(block.size()));
        if (!bytes || PyList_Append(list, bytes) < 0) {
            Py_XDECREF(bytes);
            Py_DECREF(list);
            return nullptr;
        }
        Py_DECREF(bytes);
    }
    PyObject *information = nullptr;
    if (withFacts) {
        facts.insert(QStringLiteral("program"), program.toJson());
        facts.insert(QStringLiteral("schema"), schema.toJson());
        information = pyJson(facts);
    } else {
        Py_INCREF(Py_None);
        information = Py_None;
    }
    if (!information) {
        Py_DECREF(list);
        return nullptr;
    }
    return Py_BuildValue("(NN)", list, information);
}

PyObject *mode_blocks_prepare(PyObject *, PyObject *args)
{
    const char *schemaJson = "", *json = "";
    Py_ssize_t schemaLength = 0, length = 0;
    PyObject *packs = nullptr;
    if (!PyArg_ParseTuple(args, "s#s#O", &schemaJson, &schemaLength, &json, &length, &packs))
        return nullptr;
    const QSharedPointer<const srpss_core::RuntimeSchema> schema = schemaArgument(schemaJson, schemaLength);
    srpss_core::ModeProgram program;
    if (!schema || !programArgument(json, length, packs, &program))
        return nullptr;
    std::unique_ptr<PreparedModeBlocks> prepared(new (std::nothrow) PreparedModeBlocks(schema, program));
    if (!prepared)
        return PyErr_NoMemory();
    PyObject *capsule = PyCapsule_New(prepared.get(), kPreparedModeBlocksCapsule, preparedModeBlocksDelete);
    if (capsule)
        prepared.release();
    return capsule;
}

PyObject *mode_blocks_prepared(PyObject *, PyObject *args)
{
    PyObject *capsule = nullptr, *correctionArgument = nullptr;
    const char *settingsJson = "", *record = nullptr, *cardJson = nullptr;
    Py_ssize_t settingsLength = 0, recordLength = 0, cardLength = 0;
    int targetWidth = 0, targetHeight = 0, withFacts = 0;
    if (!PyArg_ParseTuple(args, "Os#y#z#(ii)|Op", &capsule, &settingsJson, &settingsLength, &record, &recordLength,
                          &cardJson, &cardLength, &targetWidth, &targetHeight, &correctionArgument, &withFacts))
        return nullptr;
    const auto *prepared = static_cast<const PreparedModeBlocks *>(PyCapsule_GetPointer(capsule,
                                                                                       kPreparedModeBlocksCapsule));
    if (!prepared)
        return nullptr;
    float correction[16] = {};
    if (!modeBlocksCorrection(correctionArgument, correction))
        return nullptr;
    return modeBlocksResult(*prepared->schema, prepared->program, settingsJson, settingsLength, record, recordLength,
                            cardJson, cardLength, targetWidth, targetHeight,
                            correctionArgument && correctionArgument != Py_None ? correction : nullptr, withFacts != 0);
}

PyObject *mode_blocks(PyObject *, PyObject *args)
{
    const char *schemaJson = "";
    Py_ssize_t schemaLength = 0;
    const char *json = "";
    Py_ssize_t length = 0;
    PyObject *packs = nullptr;
    const char *settingsJson = "";
    Py_ssize_t settingsLength = 0;
    const char *record = nullptr;
    Py_ssize_t recordLength = 0;
    const char *cardJson = nullptr;
    Py_ssize_t cardLength = 0;
    int targetWidth = 0;
    int targetHeight = 0;
    PyObject *correctionArgument = nullptr;   // N3.2: an optional clip correction (16 floats, column-major)
    if (!PyArg_ParseTuple(args, "s#s#Os#y#z#(ii)|O", &schemaJson, &schemaLength, &json, &length, &packs, &settingsJson,
                          &settingsLength, &record, &recordLength, &cardJson, &cardLength, &targetWidth, &targetHeight,
                          &correctionArgument))
        return nullptr;
    float correction[16] = {};
    const bool corrected = correctionArgument && correctionArgument != Py_None;
    if (!modeBlocksCorrection(correctionArgument, correction))
        return nullptr;
    const QSharedPointer<const srpss_core::RuntimeSchema> schema = schemaArgument(schemaJson, schemaLength);
    srpss_core::ModeProgram program;
    if (!schema || !programArgument(json, length, packs, &program))
        return nullptr;
    return modeBlocksResult(*schema, program, settingsJson, settingsLength, record, recordLength, cardJson, cardLength,
                            targetWidth, targetHeight, corrected ? correction : nullptr, true);
}

PyObject *mode_program_layout(PyObject *, PyObject *args)
{
    const char *json = "";
    Py_ssize_t length = 0;
    PyObject *packs = nullptr;
    if (!PyArg_ParseTuple(args, "s#O", &json, &length, &packs))
        return nullptr;
    srpss_core::ModeProgram program;
    if (!programArgument(json, length, packs, &program))
        return nullptr;
    return pyJson(program.toJson());
}

// 19 Dec: programs parsed in turn with one item's unpacked shaders (GPU-free): after each, the shaders it holds and
// the packs it has decompressed in all.
PyObject *mode_program_unpacked_counts(PyObject *, PyObject *args)
{
    PyObject *programs = nullptr;
    if (!PyArg_ParseTuple(args, "O", &programs))
        return nullptr;
    const Py_ssize_t count = PySequence_Size(programs);
    if (count < 0)
        return nullptr;
    srpss_core::UnpackedShaders unpacked;
    PyObject *out = PyList_New(count);
    for (Py_ssize_t i = 0; out && i < count; ++i) {
        PyObject *entry = PySequence_GetItem(programs, i); // a new reference
        const char *json = "";
        Py_ssize_t length = 0;
        PyObject *packs = nullptr;
        srpss_core::ModeProgram program;
        const bool parsed = entry && PyArg_ParseTuple(entry, "s#O", &json, &length, &packs)
            && programArgument(json, length, packs, &program, &unpacked);
        Py_XDECREF(entry);
        PyObject *pair = parsed ? Py_BuildValue("(nK)", Py_ssize_t(unpacked.size()),
                                                static_cast<unsigned long long>(unpacked.unpacked()))
                                : nullptr;
        if (!pair || PyList_SetItem(out, i, pair) < 0)     // PyList_SetItem steals the pair
            Py_CLEAR(out);
    }
    return out;
}

// Audit 14 Nov, L2: one block of a pack packed from name -> numbers, as the core packs it (GPU-free).
PyObject *program_block_pack(PyObject *, PyObject *args)
{
    PyObject *pack = nullptr;
    const char *blockName = nullptr;
    const char *json = "";
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "Oss#", &pack, &blockName, &json, &length))
        return nullptr;
    QByteArray qsb;
    QJsonObject values;
    if (!packArgument(pack, &qsb) || !settingsArgument(json, length, &values))
        return nullptr;
    if (qsb.isEmpty()) {
        PyErr_SetString(PyExc_ValueError, "a pack is the bytes of a .qsb");
        return nullptr;
    }
    const srpss_core::BlockLayout layout = srpss_core::BlockLayout::reflect(QShader::fromSerialized(qsb),
                                                                            QByteArray(blockName));
    if (!layout.valid()) {
        PyErr_Format(PyExc_ValueError, "the pack holds no block named %s", blockName);
        return nullptr;
    }
    srpss_core::BlockValues block(layout);
    QString error;
    if (!block.setJson(values, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    QJsonObject facts;
    facts.insert(QStringLiteral("layout"), layout.toJson());
    facts.insert(QStringLiteral("unfilled"), QJsonArray::fromStringList(block.unfilled()));
    return Py_BuildValue("(y#N)", block.bytes().constData(), Py_ssize_t(block.bytes().size()), pyJson(facts));
}

PyObject *backdrop_levels(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::BackdropItem *item = backdropOf(handle);
    if (!item)
        return nullptr;
    QList<srpss_core::BackdropLevelPixels> levels;
    if (!item->takeLevels(&levels))
        Py_RETURN_NONE;
    PyObject *list = PyList_New(0);
    for (const srpss_core::BackdropLevelPixels &level : levels) {
        const QByteArray name = level.name.toUtf8();
        PyObject *entry = Py_BuildValue("(s#iiy#)", name.constData(), Py_ssize_t(name.size()), level.size.width(),
                                        level.size.height(), level.rgba.constData(), Py_ssize_t(level.rgba.size()));
        if (!entry) {
            Py_DECREF(list);
            return nullptr;
        }
        PyList_Append(list, entry);
        Py_DECREF(entry);
    }
    return list;
}

PyObject *backdrop_pyramid_sizes(PyObject *, PyObject *args)
{
    int width = 0;
    int height = 0;
    if (!PyArg_ParseTuple(args, "ii", &width, &height))
        return nullptr;
    QJsonArray sizes;
    for (const QSize &s : srpss_core::backdropPyramidSizes(QSize(width, height)))
        sizes.append(QJsonArray { s.width(), s.height() });
    QJsonArray names;
    for (int i = 0; i < int(srpss_core::BackdropLevel::Count); ++i)
        names.append(srpss_core::backdropLevelName(srpss_core::BackdropLevel(i)));
    QJsonObject o;
    o.insert(QStringLiteral("sizes"), sizes);
    o.insert(QStringLiteral("levels"), names);
    return pyJson(o);
}

// ------------------------------------------------------------ the arithmetic of a window's frame (window_frame.h)

PyObject *window_frames_live(PyObject *, PyObject *)
{
    return PyLong_FromLong(srpss_core::liveWindowFrames());
}

PyObject *window_frame_client(PyObject *, PyObject *args)
{
    srpss_core::FrameRect window;
    srpss_core::FrameRect work;
    srpss_core::FrameRect monitor;
    srpss_core::FrameRect desktop;
    int bars = 0;
    double ratio = 1.0;
    if (!PyArg_ParseTuple(args, "(iiii)(iiii)(iiii)(iiii)id", &window.left, &window.top, &window.right, &window.bottom,
                          &work.left, &work.top, &work.right, &work.bottom, &monitor.left, &monitor.top, &monitor.right,
                          &monitor.bottom, &desktop.left, &desktop.top, &desktop.right, &desktop.bottom, &bars, &ratio))
        return nullptr;
    const srpss_core::FrameRect client = srpss_core::maximisedClient(window, work, monitor, desktop, bars, ratio);
    return Py_BuildValue("(iiii)", client.left, client.top, client.right, client.bottom);
}

PyObject *window_frame_hit(PyObject *, PyObject *args)
{
    srpss_core::FrameRect client;
    srpss_core::FrameRect button;
    int grip = 0;
    int corner = 0;
    int sizable = 1;
    int x = 0;
    int y = 0;
    if (!PyArg_ParseTuple(args, "(iiii)(iiii)iipii", &client.left, &client.top, &client.right, &client.bottom,
                          &button.left, &button.top, &button.right, &button.bottom, &grip, &corner, &sizable, &x, &y))
        return nullptr;
    return PyLong_FromLong(long(srpss_core::frameHit(client, button, grip, corner, sizable != 0, x, y)));
}

} // namespace

PyMethodDef srpss_module::kHarnessMethods[] = {
    { "process_counters", process_counters, METH_NOARGS,
      "() -> JSON str: handles, GDI and USER objects, threads, private bytes, working set (lifecycle proofs)." },
    { "vulkan_set_phase", vulkan_set_phase, METH_VARARGS,
      "(phase) -> None: the phase the validation messages that follow are counted under." },
    { "validation_message", validation_message, METH_VARARGS,
      "(id, text) -> bool: an error said about a call of this module's own (what Qt alone is excused for)." },
    { "host_reattach", host_reattach, METH_VARARGS, "(handle) -> None: a new frame driver on the host's window." },
    { "host_detach", host_detach, METH_VARARGS,
      "(handle, at_frame_edge=False) -> None: the frame driver stops and releases on the render thread; at_frame_edge "
      "(N3.6, harness, a hidden host) releases inside its next frame as a window host does." },
    { "raw_vulkan_counts", raw_vulkan_counts, METH_NOARGS,
      "() -> JSON str: N3.6's deferred raw Vulkan objects: deferred, released at frame edges, released at idle, "
      "pending." },
    { "mesh_shader_counts", mesh_shader_counts, METH_NOARGS,
      "() -> JSON str: ABI 86's mesh forms: draws, workgroups, pipelines, vertex_forms (passes built without theirs)." },
    { "host_invalidate_scene_graph", host_invalidate_scene_graph, METH_VARARGS,
      "(handle) -> None: harness; invalidate the hidden host's actual scene graph on its render thread; close next." },
    { "host_force_device_lost", host_force_device_lost, METH_VARARGS,
      "(handle, swap_device=True) -> None: harness (N3.6); the hidden host's next frame takes the lost path (a new "
      "device, Qt's QRhi and every core object made again); swap_device False keeps the device (the control)." },
    { "host_inject_device_lost", host_inject_device_lost, METH_VARARGS,
      "(handle, sticky=False) -> None: harness (N3.6 audit 11 M1, Vulkan); Qt's queue answers its next vkQueueSubmit "
      "(sticky: every one until the device goes) with VK_ERROR_DEVICE_LOST, so Qt's QRhi reports the loss itself. A "
      "hidden or (ABI 50) a window host: a window's loss is met by Qt's own render loop." },
    { "rhi_owned_counts", rhi_owned_counts, METH_NOARGS,
      "() -> JSON str: N3.6 audit 11 L1; the core's QRhi resource wrappers live (live_total)." },
    { "host_probe", host_probe, METH_VARARGS,
      "(handle, config_json='') -> None: the probe pass from the next frame; empty removes it." },
    { "host_probe_readback", host_probe_readback, METH_VARARGS,
      "(handle) -> None: the next recorded probe pass reads its target back." },
    { "host_probe_result", host_probe_result, METH_VARARGS,
      "(handle) -> dict | None: the last completed probe readback (facts JSON, raw RGBA rows, size, frame)." },
    { "host_load", host_load, METH_VARARGS,
      "(handle, config_json='') -> None: the known-cost pass (width, height, draws, iterations, timing 'pass' or "
      "'before') from the next frame; empty removes it." },
    { "gpu_timer_live", gpu_timer_live, METH_NOARGS,
      "() -> JSON str: GPU timers alive in the process and their query objects (pools, queries)." },
    { "live_hosts", live_hosts, METH_NOARGS, "() -> int: hosts not closed." },
    { "composite_live", composite_live, METH_NOARGS,
      "() -> JSON str: composite items, surfaces and their QRhi objects alive in the process, Spectrum sources and "
      "their QRhi objects." },
    { "composite_spectrum_head", composite_spectrum_head, METH_VARARGS,
      "(handle) -> dict | None: the bound stream's newest whole slot head; consumes nothing (D2's head read)." },
    { "composite_spectrum_state", composite_spectrum_state, METH_VARARGS,
      "(handle) -> JSON str: the stream, its reader, the card, syncs, accepted frames, records and draws." },
    { "composite_spectrum_wait_paused", composite_spectrum_wait_paused, METH_VARARGS,
      "(handle, timeout_ms) -> bool: the pause_in_copy hook: the bound reader is paused inside a copy." },
    { "composite_spectrum_resume", composite_spectrum_resume, METH_VARARGS,
      "(handle) -> None: the pause_in_copy hook: the paused read goes on." },
    { "spectrum_block", spectrum_block, METH_VARARGS,
      "(record_bytes, presentation_json, qsb_bytes | None, settings_json) -> (bytes | None, facts JSON str): the "
      "SpectrumDraw block the native Spectrum uploads for this record, card and program (GPU-free; None when nothing "
      "is drawn, with the reason; facts' 'unfilled' names members no side filled)." },
    { "spectrum_block_layout", spectrum_block_layout, METH_VARARGS,
      "(qsb_bytes | None = None) -> JSON str: SpectrumDraw as the pack reflects it (size, binding, members) and the "
      "members the core fills per frame ('frame_members')." },
    { "field_recipe_check", field_recipe_check, METH_VARARGS,
      "(recipe_json, packs, blocks) -> JSON str: ABI 43, GPU-free: the recipe's admission against its packs' "
      "reflection ({ok, error?, recipe?: the reflected bindings per dispatch})." },
    { "field_counts", field_counts, METH_NOARGS,
      "() -> JSON str: ABI 43, the field recorders' counts (recipes recorded, dispatches, pipelines made, recorders)." },
    { "window_edges_self_test", window_edges_self_test, METH_NOARGS,
      "() -> JSON str: audit N38 M1, GPU-free: a window's frame count with two drivers' edges in each of two frames "
      "(edges seen, total): one per frame." },
    { "gpu_timer_ring_simulation", gpu_timer_ring_simulation, METH_VARARGS,
      "(ring, frames, lag, abandon, frames_in_flight=0, read_edges=0) -> JSON str: R-223, GPU-free: the GPU timer's "
      "ring over frames whose results arrive lag edges late (< 0: never), with or without abandoning a slot unread "
      "longer than the ring; ABI 91: frames_in_flight > 0 with Vulkan's fence, read_edges > 0 in place of the timer's "
      "own rule ({timed, results, stale, busy, abandoned, ring_frames})." },
    { "content_latch_simulation", content_latch_simulation, METH_VARARGS,
      "(records_per_second, seconds, fails_for_seconds) -> JSON str: ABI 91, GPU-free: when a content whose every build "
      "fails for that long (< 0: for good) is tried again with the same inputs, and when it stands ({tries, stands_at, "
      "retry_every, retries, slow_retry_s})." },
    { "job_service_self_test", job_service_self_test, METH_VARARGS,
      "(script_json) -> JSON str: N3.8's GPU-free test of the job service's thread, latch, cancellation and teardown "
      "under a scripted backend (tests/test_native_core_jobs.py)." },
    { "pipeline_cache_self_test", pipeline_cache_self_test, METH_VARARGS,
      "(directory) -> JSON str: N3.6's GPU-free test of the core's pipeline cache file (the format's accept and every "
      "refusal, the round trip, two writers replacing it while it is read) in directory "
      "(tests/test_native_core_pipeline_cache.py)." },
    { "pipelines_state", pipelines_state, METH_NOARGS,
      "() -> JSON str: ABI 92, the door's counts by asker (made, failed, long, ms, longest_ms, keys), the pipelines "
      "held, the ones no recipe holds with the reason, in_flight, the salt." },
    { "pipeline_door_self_test", pipeline_door_self_test, METH_VARARGS,
      "(salt) -> JSON str: ABI 92, GPU-free (tests/test_native_core_pipelines.py)." },
    { "shader_code_name", shader_code_name, METH_VARARGS,
      "(pack) -> str: ABI 92, the name recipes give this pack's code: BLAKE2b-256 of its SPIR-V, hex ('': it holds "
      "none)." },
    { "gl_shader_warm_state", gl_shader_warm_state, METH_VARARGS,
      "(with_log=False) -> JSON str: the OpenGL warmer's facts (started, setup_error, queued, pending, linked, failed, "
      "skipped, total_ms, max_ms, log)." },
    { "gl_shader_warm_stop", gl_shader_warm_stop, METH_NOARGS,
      "() -> None: GUI thread: the OpenGL warmer's thread stopped and joined, bounded (also at aboutToQuit, the "
      "application's destructor and the module's free); RuntimeError off the GUI thread." },
    { "mode_core_members", mode_core_members, METH_NOARGS,
      "() -> JSON str: the core's conventions, the members it fills for every mode ([name, components, from_card])." },
    { "mode_core_values", mode_core_values, METH_VARARGS,
      "(name, card_json, (target_w, target_h)) -> list of float: the core member's numbers for this card and target "
      "(its own row's values); KeyError for a name the core does not fill." },
    { "composite_mode_head", composite_mode_head, METH_VARARGS,
      "(handle) -> dict | None: the mode stream's newest whole slot head; consumes nothing." },
    { "composite_mode_diagnostic_warm_all", composite_mode_diagnostic_warm_all, METH_VARARGS,
      "(handle, enabled) -> None: per-source diagnostic policy (default off). An existing record completes queued "
      "pipelines and prepares new texture/field generations through their canonical in-frame paths, then may draw "
      "immediately; requests no extra frame or target-texture readback. Reported as "
      "diagnostic_warm_all in mode state; ends with the source or an explicit disable." },
    { "composite_mode_target_read", composite_mode_target_read, METH_VARARGS,
      "(handle) -> None: N3.1, harness: a readback of every scene target's readable texture at the next record." },
    { "composite_mode_target_pixels", composite_mode_target_pixels, METH_VARARGS,
      "(handle) -> list | None: N3.1, harness: the readback once complete, each {name, level, size, content, format, samples, "
      "data} (rows top first on every backend)." },
    { "composite_mode_storage_read", composite_mode_storage_read, METH_VARARGS,
      "composite_mode_storage_read(handle): N3.3 harness, read every storage buffer and image back at the next record" },
    { "composite_mode_storage_data", composite_mode_storage_data, METH_VARARGS,
      "composite_mode_storage_data(handle) -> list | None: N3.3 harness, the storage readback once completed" },
    { "mesh_buffer_arena_layout", mesh_buffer_arena_layout, METH_VARARGS,
      "([block sizes], alignment) -> ([offsets], size): D15 point 3's block arena layout (GPU-free)." },
    { "upscaler_benchmark", upscaler_benchmark, METH_VARARGS,
      "(vk_device_handle, width=3840, height=2160, frames=96, model='') -> dict: each upscaler's GPU time (19 Dec), "
      "DLSS's with the model of that letter (ABI 97)." },
    { "upscale_steps", upscale_steps, METH_VARARGS,
      "(records_json) -> str: ABI 89, harness: what an upscaled card shows over a list of records, by the core's rule "
      "alone (scene_upscale.h upscaleSteps)." },
    { "upscaler_facts", upscaler_facts, METH_VARARGS,
      "(vk_device_handle, module_dir) -> dict: DLSS and FSR built in and available on a core device (19 Dec)." },
    { "vulkan_device_facts", vulkan_device_facts, METH_VARARGS,
      "(vk_device_handle) -> dict: N3.2, the limits and draw features of a device the core created ({} otherwise)." },
    { "scene_target_next_allocation", scene_target_next_allocation, METH_VARARGS,
      "((current_w, current_h), (needed_w, needed_h), anchored=False) -> ((w, h), reason): D14's allocation rule, or an "
      "anchored scene's (GPU-free)." },
    { "scene_target_viewport", scene_target_viewport, METH_VARARGS,
      "(y_up_in_framebuffer, (alloc_w, alloc_h), (content_w, content_h)) -> (x, y, w, h): D14's content viewport in "
      "QRhi's convention (GPU-free)." },
    { "scene_target_clamp", scene_target_clamp, METH_VARARGS,
      "([supported counts], requested) -> int: D14's sample clamp (GPU-free)." },
    { "scene_target_pass_clear", scene_target_pass_clear, METH_VARARGS,
      "(program_json, packs, samples=0) -> JSON str: N5.2h; per scene target the colour OpenGL's pass clears it to "
      "instead of its clearing draw, or null (the draw); samples 0: each declaration's own (GPU-free)." },
    { "mode_blocks", mode_blocks, METH_VARARGS,
      "(schema_json, program_json, packs, settings_json, record_bytes, card_json | None, (target_w, target_h)) -> "
      "([block bytes per pass], facts JSON str): what a generic mode uploads for this record (GPU-free); ValueError "
      "with the reason when refused (an unknown or unfilled member, a name with two owners, a field that does not "
      "fit, a value with no defined conversion)." },
    { "mode_blocks_prepare", mode_blocks_prepare, METH_VARARGS,
      "(schema_json, program_json, packs) -> capsule: retain an immutable diagnostic schema and reflected program "
      "until the last capsule reference is released (GPU-free; no renderer or global cache)." },
    { "mode_blocks_prepared", mode_blocks_prepared, METH_VARARGS,
      "(capsule, settings_json, record_bytes, card_json | None, (target_w, target_h), correction=None, "
      "with_facts=False) -> ([block bytes per pass], facts JSON str | None): the same admission and packing as "
      "mode_blocks using a prepared program; request invariant facts once after the first successful input. "
      "Arguments are positional. The capsule holds no changing settings, card, record or packed blocks." },
    { "mode_program_unpacked_counts", mode_program_unpacked_counts, METH_VARARGS,
      "([(program_json, packs), ...]) -> [(held, unpacked)]: one item's shaders after each program's parse, and how "
      "many packs it has unpacked itself." },
    { "mode_program_layout", mode_program_layout, METH_VARARGS,
      "(program_json, packs) -> JSON str: the program's passes, blends, uv inputs, samplers and reflected blocks." },
    { "program_block_pack", program_block_pack, METH_VARARGS,
      "(qsb_bytes, block_name, values_json) -> (bytes, facts JSON str): one reflected block packed by name (GPU-free; "
      "facts: layout, unfilled); ValueError when a value is refused." },
    { "backdrop_levels", backdrop_levels, METH_VARARGS,
      "(handle) -> [(name, width, height, rgba bytes)] or None: the last readback's levels, once complete (taken)." },
    { "backdrop_pyramid_sizes", backdrop_pyramid_sizes, METH_VARARGS,
      "(width, height) -> JSON str: the level sizes of a window (the Python pyramid_sizes) and the level names." },
    { "window_frames_live", window_frames_live, METH_NOARGS, "() -> int: the windows that hold a frame of ours." },
    { "window_frame_client", window_frame_client, METH_VARARGS,
      "(window, work, monitor, desktop, hiding_bars, ratio) -> (left, top, right, bottom): a maximised window's client "
      "area; every rectangle in device pixels; hiding_bars: 1 left, 2 top, 4 right, 8 bottom." },
    { "window_frame_hit", window_frame_hit, METH_VARARGS,
      "(client, button, grip, corner, sizable, x, y) -> int: what Windows is told lies there (HTCLIENT and so on)." },
    { nullptr, nullptr, 0, nullptr }
};
