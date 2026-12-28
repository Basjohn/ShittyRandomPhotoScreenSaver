// The switches of the checks and tools: each makes the core draw wrongly, or in an older way, or measure itself, on
// purpose, for the whole process. The product never sets one (module_harness_switches.cpp does, for Python's
// stage_control, scene_target_control, compute_control, mesh_buffer_control and the scene_*_control entries) and every
// default is the product's way. What draws asks them here, on any thread; each says when it is read.
#pragma once

#include <QtCore/QByteArray>
#include <QtCore/QList>

namespace srpss_core {

// ------------------------------------------------------------------------- transparency, bloom, defocus (D17)

void setSkipBlendGate(bool skip);               // the gates answer "admitted" whatever the device (read at a build)
bool skipBlendGate();
void setBlendFormatsMissing(bool missing);      // the blendable-format fact read as false (read at a gate)
bool blendFormatsMissing();
void setSampleShadingMissing(bool missing);     // the per-sample shading fact read as false (read at a gate)
bool sampleShadingMissing();
void setTransparencyFirstSample(bool first);    // the per-sample resolve reads sample 0 (read at a build)
bool transparencyFirstSample();
void setSkipBloomPrime(bool skip);              // the bloom upsample's rule C prime skipped (read per record)
bool skipBloomPrime();
void setBloomSameTexture(bool same);            // an upsample samples the level it draws into (read at a build)
bool bloomSameTexture();
// ABI 27's negative control: the bloom's grid and the composite's texel anchored at the target's origin again (as before
// ABI 27), not at the item's own pixel (u_scene_item reads the whole target; read per record).
void setBloomAtTargetOrigin(bool atOrigin);
bool bloomAtTargetOrigin();
// ABI 29's negative control: a turned card's scene anchored in the surface's (turned) frame, as ABI 28 anchors an
// unturned one, not in the window's frame its composite declares (u_scene_from_target the surface's; read per record).
void setSceneFrameSurface(bool surface);
bool sceneFrameSurface();
// ABI 32's negative control: the mode's v_uv passes on the surface draw over the full triangle again (as before ABI 32),
// not over the card's own quad (mode_content.cpp cardQuad; read per record).
void setCardTriangle(bool triangle);
bool cardTriangle();
// N5.2h's negative control: the mode's surface cleared at its first run by the full-triangle clearing draw again (as
// before N5.2h and, on Vulkan, ABI 96), not by the pass's own clear (targets.h clearingRenderTarget; read per record).
void setSurfaceClearDraw(bool draw);
bool surfaceClearDraw();
// N5.2h's scene negative control: a scene target's first run cleared by its clearing draw (scene_clear<n>) again, not by
// its pass's own clear (scene_targets.h clearingTarget; read per record).
void setSceneClearDraw(bool draw);
bool sceneClearDraw();
void setSkipStageRelease(bool skip);            // the stages' objects left behind at a release (counted)
bool skipStageRelease();
void setSkipReadChain(bool skip);               // the defocus run's chainShaderReads skipped (read per record)
bool skipReadChain();
// This texture or target create attempt of one sync fails (0: off), or this sampler, binding or pipeline create attempt
// of a build or rebind. The bounds are the stages' own (kMaxStageAllocationAttempts, kMaxStageBuildAttempts).
void setStageAllocationFailure(int attempt);
int stageAllocationFailure();
void setStageBuildFailure(int attempt);
int stageBuildFailure();
// The defocus cost's diagnosis (the lead, 15 Nov), OpenGL only: GL timestamps before the gather, between it and the
// sprites, and after them, read back latched (never waited for) at a later record; their sums join composite_live
// (stage_defocus_timed, stage_gather_gpu_ns, stage_sprites_gpu_ns). Off: no query object and no call.
void setTimeDefocusDraws(bool on);
// The same external-command boundaries without queries. Query mode wins if both are on.
void setFlushDefocusDraws(bool on);
void setFlushDefocusBoundary(int mark, bool on); // one of the three sites alone (0..2)
void setDeclareDefocusExternal(bool on);         // declaration only, without external-command boundaries or queries
void setDisableDefocusComputeTracking(bool on);  // tracking flag only; the check proves the whole program has no compute
int defocusDrawControl();                        // bit 0: queries; 1..3: the sites; 4: declaration; 5: no tracking
void setSkipDefocusSprites(bool on);             // no highlight sprites, to split the step's cost
bool skipDefocusSprites();
void setDefocusSpritesUncull(bool on);           // the sprites without their cull (the instanced draw)
bool defocusSpritesUncull();
void setDefocusGatherWhole(bool on);             // the gather over the whole frame, no tiles (the A/B)
bool defocusGatherWhole();
// A new number at every change of a switch above that a gate or build reads (a content's gate is decided again only
// then).
quint64 stageControlGeneration();

// ------------------------------------------------------------------------- scene targets (D14)

// By name: content_at_top, one_pixel_bucket, skip_scissor, oversize_viewport (0 or 1), allocation_steps (0..32; a limit
// bounds one record's warm-up steps, 0 lifts it). False for another name or value.
bool setSceneTargetControl(const QByteArray &name, int value);
bool sceneContentAtTop();
bool sceneOnePixelBucket();
int sceneAllocationStepLimit();
bool sceneScissorEnabled();
bool sceneOversizeViewport();
// The clamp's negative control: counts taken out of every device's supported set, and a new number at every change (a
// target set reads QRhi's counts again only then: audit 2, M5).
void setRemovedSampleCounts(const QList<int> &removed);
QList<int> removedSampleCounts();
quint64 removedSampleCountsGeneration();
// The depth's rule C, and the resolves' prime (audit 2, H1: targets.h primeResolvesForPass), left out: a run with
// synchronisation validation shows what each prevents.
void setSkipDepthPrime(bool skip);
bool skipDepthPrime();
void setSkipResolvePrime(bool skip);
bool skipResolvePrime();
void setNearestFirstSample(bool firstOnly);     // the nearest resolve takes sample 0, not the minimum (read at a build)
bool nearestFirstSample();
void setResolveEveryRun(bool every);            // ABI 82: every run resolves all that is read (read per record; the A/B)
bool resolveEveryRun();

// ------------------------------------------------------------------------- meshes (D15) and mesh shaders

// - hide the draw-parameters features: a batched pass is recorded one draw a batch on every device;
// - a direct draw's firstInstance (0 by the rule; 3 shows QRhi's OpenGL backend ignores it);
// - every stream recreated at each record (the no-allocation proof's control);
// - the content's release skips its meshes (the retirement proof's control: counts left above zero);
// - an instance stream drawn its pass's count up to its capacity, past its used records (the used round's control,
//   audit 4 H2: the bytes past the used length alternate between frame slots on Vulkan).
void setHideDrawParameters(bool hide);
bool hideDrawParameters();
void setDirectFirstInstance(quint32 first);
quint32 directFirstInstance();
void setRecreateStreams(bool recreate);
bool recreateStreams();
void setSkipMeshRelease(bool skip);
bool skipMeshRelease();
void setInstancesPastUsed(bool past);
bool instancesPastUsed();
// - ABI 41 (N5.2f, N4.c): hide QRhi::DrawIndirect (and with it DrawIndirectMulti and the draw-parameters forms): an
//   indirect pass is refused with its reason and computeDeviceFacts reports both false, so a population's cull path
//   (drawn where the device reports no DrawIndirect) is proved on a device that has it.
void setHideDrawIndirect(bool hide);
bool hideDrawIndirect();
// ABI 98: the barrier before what a run's mesh stages read (mesh_shader_pass.h makeMeshReadsReady) noted and never
// recorded, so the validation layer's shader-access checks can be seen to miss it, and its cost to a record timed.
void setSkipMeshReadsReady(bool skip);
bool skipMeshReadsReady();

// ------------------------------------------------------------------------- compute (D16)

// - every written binding recorded as a read (QRhi then derives no barrier for the write: read-after-write's control);
// - consecutive dispatching compute entries recorded in one QRhi compute pass (write-after-read's control);
// - every compute entry dispatched at every drawn record (the trigger's control: a stateful pass integrates twice);
// - the content's release skips its storage (the retirement proof's control: counts left above zero).
void setComputeWriteAsRead(bool on);
bool computeWriteAsRead();
void setComputeSinglePass(bool on);
bool computeSinglePass();
void setComputeTriggerEveryRecord(bool on);
bool computeTriggerEveryRecord();
void setSkipStorageRelease(bool on);
bool skipStorageRelease();
// ABI 33 (N5.4): a faked device without linear filtering of 32-bit float formats (rgba32f, r32f): the negative control
// of compute_passes.h's linear-filter check.
void setComputeNoFloat32Linear(bool on);
bool computeNoFloat32Linear();

// ------------------------------------------------------------------------- what is timed and drawn (gpu_timer.h)

// N5.2h, time_scene_passes. While it is on and a host's timer runs, the frame driver does not bracket a surface's record
// whole (OpenGL's GL_TIME_ELAPSED queries cannot nest) but hands the record its unit brackets, so each unit is a
// ScenePass figure. Off (the default) nothing changes: the brackets stay null.
void setTimeScenePasses(bool on);
bool timeScenePasses();
// N5.2h, time_scene_run_parts: under time_scene_passes, a scene target's run is timed as RunOpen, a RunDepth and a
// RunDraw per pass and RunResolve in place of its Unit.
void setTimeSceneRunParts(bool on);
bool timeSceneRunParts();
// count_scene_passes (the 21 Dec 2026 waste audit): under time_scene_passes on Vulkan each ScenePass scope also holds a
// pipeline-statistics query and a precise occlusion query, so a unit says how many fragments it shaded and how many
// samples it left standing, beside its time. Both are begun and ended outside the unit's render passes, so a run's parts
// are never counted (a query begun in one secondary command buffer cannot end in another): split_scene_runs gives a
// pass's counts. Off (the default) there is no such pool and no command. Never with an upscale step in the program: its
// commands are the SDK's.
// ABI 98: a run that draws a mesh form is recorded into command buffers of its own, over which no query may stay open.
// Its mesh draws hold a pair each in their own commands (GpuTimer::beginDraw), and the unit has their sum: the fragments
// and the samples that passed, without vertices and primitives, which no query may count round a mesh draw, and without
// the target's clearing draw. A run that draws both kinds has no counts: split_scene_runs tells its passes apart.
void setCountScenePasses(bool on);
bool countScenePasses();
// split_scene_runs: every pass is a run of its own (its target's load, store and resolves with it), so a unit's counts
// are one pass's. The picture is the merged run's; its times are not. A persistent target's run and a cube face's stay
// whole.
void setSplitSceneRuns(bool on);
bool splitSceneRuns();
// skip_scene_passes: the named passes draw nothing (a drawing pass or a defocus step), so what a pass adds to the picture
// is what changes without it. The generation moves with the list (0: never set).
void setSkippedScenePasses(const QList<QByteArray> &names);
QList<QByteArray> skippedScenePasses(quint64 *generation);
quint64 skippedScenePassesGeneration();

// ------------------------------------------------------------------------- the upscale step (upscalers.h)

void setUpscaleWaitReady(bool wait);            // a request waits for the initialisation: a take's frames are DLSS's
bool upscaleWaitReady();                        // from its first, as before ABI 74
void setUpscaleLiftOnly(bool lift);             // DLSS treated as unavailable: the lift's proof
bool upscaleLiftOnly();
void setUpscaleRefuseFeature(bool refuse);      // ABI 89: no feature and no context is made: the refusal's proof
bool upscaleRefuseFeature();

// ------------------------------------------------------------------------- devices (read at each one's creation)

void setDeviceWithoutIndependentBlend(bool without); // D17: made with independentBlend off and its fact false
bool deviceWithoutIndependentBlend();
void setDeviceWithoutMeshShader(bool without);  // ABI 50: made as if VK_EXT_mesh_shader were not offered
bool deviceWithoutMeshShader();
// ABI 98: as if the driver offered none of the extensions the upscalers ask for. DLSS is refused there by its reason,
// never started on a device it could not run on.
void setDeviceWithoutUpscalerExtensions(bool without);
bool deviceWithoutUpscalerExtensions();
// ABI 88: as if the graphics family offered one queue, as AMD's and Intel's usually does: no uploads off the frame, the
// prime threads on another family's queues.
void setDeviceWithOneGraphicsQueue(bool one);
bool deviceWithOneGraphicsQueue();

} // namespace srpss_core
