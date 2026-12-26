// Transparency and post-processing stages (N3.4, D17): post_stages.h has the contract.
#include "post_stages.h"
#include "frame_work.h"
#include "gl_sampler_state.h"

#include "conventions.h"
#include "core_shader_files.h" // the stages' shaders (shaders/scene_oit_resolve*, bloom_*, composite_*, defocus_*)
#include "targets.h"
#include "vulkan_context.h"
#include "mesh_buffers.h"
#include "rhi_owned.h"

#include <QtCore/QAtomicInteger>
#include <QtCore/QJsonObject>
#include <QtCore/QMutex>
#include "mesh_shader_pass.h"

#include <QtGui/QColor>
#include <QtGui/QOpenGLContext>
#include <rhi/qrhi_platform.h>

#include <cmath>

namespace srpss_core {

bool WarmUnit::create() const
{
    if (mesh)
        return mesh->create();
    if (post)
        return graphics ? post->createWarmUnit(graphics) : (compute && post->createWarmUnit(compute));
    return graphics ? createPipeline(graphics) : (compute && createPipeline(compute));
}

namespace {

QAtomicInteger<int> g_skipBlendGate { 0 };
QAtomicInteger<int> g_blendFormatsMissing { 0 };
QAtomicInteger<int> g_sampleShadingMissing { 0 };
QAtomicInteger<int> g_transparencyFirstSample { 0 };
QAtomicInteger<int> g_skipBloomPrime { 0 };
QAtomicInteger<int> g_bloomSameTexture { 0 };
QAtomicInteger<int> g_bloomAtTargetOrigin { 0 };
QAtomicInteger<int> g_sceneFrameSurface { 0 };
QAtomicInteger<int> g_cardTriangle { 0 };
QAtomicInteger<int> g_surfaceClearDraw { 0 };    // N5.2h
QAtomicInteger<int> g_sceneClearDraw { 0 };      // N5.2h
QAtomicInteger<int> g_skipStageRelease { 0 };
QAtomicInteger<int> g_skipReadChain { 0 };
QAtomicInteger<int> g_stageAllocationFailure { 0 };
QAtomicInteger<int> g_stageBuildFailure { 0 };
QAtomicInteger<int> g_timeDefocusDraws { 0 }; // bit 0: queries; 1..3: boundary sites; 4: declaration; 5: disable tracking
QAtomicInteger<qint64> g_defocusFlushes { 0 };
QAtomicInteger<int> g_skipDefocusSprites { 0 };   // harness (19 Dec): the step's cost split, no sprites
QAtomicInteger<int> g_defocusSpritesNoFill { 0 }; // harness (19 Dec): sprites' vertices without their fill
QAtomicInteger<int> g_defocusSpritesUncull { 0 }; // harness (19 Dec): the sprites' instanced draw, no cull
constexpr quint32 kSpriteSegment = 256;            // defocus_cull.comp's SEGMENT (its workgroup size)
QAtomicInteger<int> g_defocusGatherWhole { 0 };    // harness (21 Dec): the gather over the whole frame, no tiles
constexpr int kGatherTile = 32;                    // defocus_tiles.comp's TILE (and defocus_tiles.vert's)
constexpr int kGatherGroup = 8;                    // its SIDE: a workgroup's tiles a side
QAtomicInteger<qint64> g_defocusExternalPasses { 0 };
QAtomicInteger<qint64> g_defocusUntrackedPasses { 0 };
QAtomicInteger<qint64> g_defocusTimed { 0 };
QAtomicInteger<qint64> g_gatherGpuNs { 0 };
QAtomicInteger<qint64> g_spritesGpuNs { 0 };
QAtomicInteger<qint64> g_defocusTimeSkipped { 0 };
QAtomicInteger<quint64> g_controlGeneration { 1 };

QAtomicInteger<int> g_bloomChains { 0 };
QAtomicInteger<int> g_defocusSteps { 0 };
QAtomicInteger<int> g_textures { 0 };
QAtomicInteger<qint64> g_bytes { 0 };
QAtomicInteger<int> g_pipelines { 0 };
QAtomicInteger<qint64> g_objectsCreated { 0 };
QAtomicInteger<qint64> g_buildFailures { 0 };
QAtomicInteger<qint64> g_rebindFailures { 0 };
QAtomicInteger<qint64> g_bloomRecords { 0 };
QAtomicInteger<qint64> g_defocusRecords { 0 };
QAtomicInteger<qint64> g_transparencyResolves { 0 };
QAtomicInteger<qint64> g_generatedMips { 0 };
QAtomicInteger<qint64> g_fallbacks { 0 };
QAtomicInteger<int> g_leftBehindObjects { 0 };
QAtomicInteger<qint64> g_stageRecordsTimed { 0 };
QAtomicInteger<qint64> g_stageRecordNs { 0 };
QAtomicInteger<int> g_environments { 0 };           // N5.2c
QAtomicInteger<qint64> g_environmentCopies { 0 };

void setControl(QAtomicInteger<int> &control, bool on)
{
    control.storeRelease(on ? 1 : 0);
    g_controlGeneration.fetchAndAddOrdered(1);
}

const char *const kStageNames[] = { "none", "transparency_resolve", "bloom", "defocus", "composite", "environment" };
const char *const kFormNames[] = { "overlay", "overlay_glow", "opaque_glow", "opaque" };
constexpr int kFormCount = int(sizeof(kFormNames) / sizeof(kFormNames[0]));

// Every level's bytes of an RGBA8 texture with a full mip chain (an environment's).
qint64 mippedRgba8Bytes(const QSize &size)
{
    qint64 bytes = 0;
    int w = size.width(), h = size.height();
    while (w > 0 && h > 0) {
        bytes += qint64(w) * qint64(h) * 4;
        if (w == 1 && h == 1)
            break;
        w = qMax(1, w / 2);
        h = qMax(1, h / 2);
    }
    return bytes;
}

qint64 levelBytes(const QSize &size, int bytesPerTexel)
{
    return size.isEmpty() ? 0 : qint64(size.width()) * qint64(size.height()) * qint64(bytesPerTexel);
}

// The skipped-release control's objects (the retirement proof's): kept, counted, until a later sync on their QRhi with
// the control off.
struct LeftBehind
{
    QRhi *rhi = nullptr;
    std::shared_ptr<void> objects;
    int count = 0;
};
QMutex &g_leftBehindMutex = *new QMutex;
QList<LeftBehind> &g_leftBehind = *new QList<LeftBehind>;

void releaseLeftBehind(QRhi *rhi)
{
    QList<LeftBehind> released;
    {
        QMutexLocker lock(&g_leftBehindMutex);
        for (qsizetype i = g_leftBehind.size() - 1; i >= 0; --i) {
            if (g_leftBehind.at(i).rhi == rhi)
                released.append(g_leftBehind.takeAt(i));
        }
    }
    for (const LeftBehind &left : released)
        g_leftBehindObjects.fetchAndAddRelaxed(-left.count);
    // `released` goes out of scope here, on the render thread, the QRhi alive: the objects are deleted.
}

QRhiGraphicsPipeline::TargetBlend premultipliedOver()
{
    QRhiGraphicsPipeline::TargetBlend b;
    b.enable = true;
    b.srcColor = QRhiGraphicsPipeline::One;
    b.dstColor = QRhiGraphicsPipeline::OneMinusSrcAlpha;
    b.srcAlpha = QRhiGraphicsPipeline::One;
    b.dstAlpha = QRhiGraphicsPipeline::OneMinusSrcAlpha;
    return b;
}

// Light added on colour, the target's alpha kept (passes.py blend_scope's default: colour ONE, ONE; alpha ZERO, ONE).
QRhiGraphicsPipeline::TargetBlend lightAdded()
{
    QRhiGraphicsPipeline::TargetBlend b;
    b.enable = true;
    b.srcColor = QRhiGraphicsPipeline::One;
    b.dstColor = QRhiGraphicsPipeline::One;
    b.srcAlpha = QRhiGraphicsPipeline::Zero;
    b.dstAlpha = QRhiGraphicsPipeline::One;
    return b;
}

QRhiGraphicsPipeline::TargetBlend masked()
{
    QRhiGraphicsPipeline::TargetBlend b;
    b.enable = false;
    b.colorWrite = QRhiGraphicsPipeline::ColorMask();
    return b;
}

} // namespace

// ------------------------------------------------------------------------------------------------- names and shaders

QString stageKindName(StageKind kind)
{
    return QLatin1String(kStageNames[qBound(0, int(kind), 5)]);
}

bool parseCompositeForm(const QString &text, CompositeForm *out)
{
    for (int i = 0; i < kFormCount; ++i) {
        if (text == QLatin1String(kFormNames[i])) {
            *out = CompositeForm(i);
            return true;
        }
    }
    return false;
}

QString compositeFormName(CompositeForm form)
{
    return QLatin1String(kFormNames[qBound(0, int(form), kFormCount - 1)]);
}

QShader compositeShader(CompositeForm form)
{
    switch (form) {
    case CompositeForm::Overlay:
        return shaderFrom(composite_overlay_frag_qsb, composite_overlay_frag_qsb_size);
    case CompositeForm::OverlayGlow:
        return shaderFrom(composite_overlay_glow_frag_qsb, composite_overlay_glow_frag_qsb_size);
    case CompositeForm::OpaqueGlow:
        return shaderFrom(composite_opaque_glow_frag_qsb, composite_opaque_glow_frag_qsb_size);
    case CompositeForm::Opaque:
        return shaderFrom(composite_opaque_frag_qsb, composite_opaque_frag_qsb_size);
    }
    return QShader();
}

QShader compositeShaftsShader(bool withGlow)
{
    return withGlow ? shaderFrom(composite_overlay_shafts_frag_qsb, composite_overlay_shafts_frag_qsb_size)
                    : shaderFrom(composite_overlay_shafts_alone_frag_qsb, composite_overlay_shafts_alone_frag_qsb_size);
}

QShader environmentShader()
{
    return shaderFrom(environment_frag_qsb, environment_frag_qsb_size);
}

QShader transparencyResolveShader(bool multisampled, bool firstSampleControl)
{
    if (!multisampled)
        return shaderFrom(scene_oit_resolve_frag_qsb, scene_oit_resolve_frag_qsb_size);
    if (firstSampleControl)
        return shaderFrom(scene_oit_resolve_sample0_frag_qsb, scene_oit_resolve_sample0_frag_qsb_size);
    return shaderFrom(scene_oit_resolve_samples_frag_qsb, scene_oit_resolve_samples_frag_qsb_size);
}

QShader bloomShader(BloomShader which)
{
    switch (which) {
    case BloomShader::DownFirst:
        return shaderFrom(bloom_down_first_frag_qsb, bloom_down_first_frag_qsb_size);
    case BloomShader::Down:
        return shaderFrom(bloom_down_frag_qsb, bloom_down_frag_qsb_size);
    case BloomShader::Up:
        return shaderFrom(bloom_up_frag_qsb, bloom_up_frag_qsb_size);
    }
    return QShader();
}

QShader defocusShader(DefocusShader which)
{
    switch (which) {
    case DefocusShader::Clip:
        return shaderFrom(defocus_clip_frag_qsb, defocus_clip_frag_qsb_size);
    case DefocusShader::Gather:
        return shaderFrom(defocus_gather_frag_qsb, defocus_gather_frag_qsb_size);
    case DefocusShader::SpritesVertex:
        return shaderFrom(defocus_sprites_vert_qsb, defocus_sprites_vert_qsb_size);
    case DefocusShader::SpritesFragment:
        return shaderFrom(defocus_sprites_frag_qsb, defocus_sprites_frag_qsb_size);
    case DefocusShader::Cull:
        return shaderFrom(defocus_cull_comp_qsb, defocus_cull_comp_qsb_size);
    case DefocusShader::Tiles:
        return shaderFrom(defocus_tiles_comp_qsb, defocus_tiles_comp_qsb_size);
    case DefocusShader::TilesVertex:
        return shaderFrom(defocus_tiles_vert_qsb, defocus_tiles_vert_qsb_size);
    }
    return QShader();
}

// ------------------------------------------------------------------------------------------------- the gate (D17 point 3)

TransparencyGate transparencyGate(QRhi *rhi, bool multisampled)
{
    TransparencyGate g;
    if (!rhi) {
        g.reason = QStringLiteral("no device");
        return g;
    }
    QString facts;
    if (rhi->backend() == QRhi::Vulkan) {
        // The core's own device facts (QRhi reports PerRenderTargetBlending true on Vulkan whatever the device:
        // research section 8): read once, at the device's creation (vulkan_context.cpp).
        const auto *handles = static_cast<const QRhiVulkanNativeHandles *>(rhi->nativeHandles());
        const QJsonObject device = handles && handles->dev
            ? vulkanDeviceFacts(quint64(reinterpret_cast<quintptr>(handles->dev))) : QJsonObject();
        if (device.isEmpty())
            facts = QStringLiteral("the device's facts are unknown (a Vulkan device the core did not create)");
        const QJsonObject blend = device.value(QStringLiteral("color_attachment_blend")).toObject();
        g.perTargetBlend = device.value(QStringLiteral("independent_blend")).toBool(false);
        g.blendFormats = blend.value(QStringLiteral("rgba16f")).toBool(false)
            && blend.value(QStringLiteral("r16f")).toBool(false);
        g.sampleShading = device.value(QStringLiteral("sample_rate_shading")).toBool(false);
    } else {
        // OpenGL: PerRenderTargetBlending is GL 4.0 (or ES 3.2); GL 3.0+ makes the float formats renderable and
        // blendable (4.6 guarantees both), and per-sample shading is GL 4.0 core. The other backends take QRhi's flag.
        g.perTargetBlend = rhi->isFeatureSupported(QRhi::PerRenderTargetBlending);
        g.blendFormats = true;
        g.sampleShading = g.perTargetBlend;
    }
    if (blendFormatsMissing())
        g.blendFormats = false;               // the harness's control
    if (sampleShadingMissing())
        g.sampleShading = false;
    QStringList missing;
    if (!facts.isEmpty())
        missing.append(facts);
    if (!g.perTargetBlend)
        missing.append(rhi->backend() == QRhi::Vulkan ? QStringLiteral("independentBlend")
                                                      : QStringLiteral("QRhi::PerRenderTargetBlending"));
    if (!g.blendFormats)
        missing.append(QStringLiteral("COLOR_ATTACHMENT_BLEND on RGBA16F and R16F"));
    if (multisampled && !g.sampleShading)
        missing.append(QStringLiteral("sampleRateShading (the per-sample resolve)"));
    g.admitted = missing.isEmpty();
    if (!g.admitted)
        g.reason = QStringLiteral("this device lacks %1").arg(missing.join(QStringLiteral(", ")));
    if (skipBlendGate()) {
        g.admitted = true;                    // the harness's negative control: drawn whatever the device lacks
        g.reason.clear();
    }
    return g;
}

bool perTargetBlendReal(QRhi *rhi, QString *reason)
{
    if (skipBlendGate())
        return true;                          // the harness's negative control (the layer then reports the pipeline)
    if (!rhi) {
        *reason = QStringLiteral("no device");
        return false;
    }
    if (rhi->backend() == QRhi::Vulkan) {
        const auto *handles = static_cast<const QRhiVulkanNativeHandles *>(rhi->nativeHandles());
        const QJsonObject device = handles && handles->dev
            ? vulkanDeviceFacts(quint64(reinterpret_cast<quintptr>(handles->dev))) : QJsonObject();
        if (device.value(QStringLiteral("independent_blend")).toBool(false))
            return true;
        *reason = device.isEmpty()
            ? QStringLiteral("the device's facts are unknown (a Vulkan device the core did not create)")
            : QStringLiteral("this Vulkan device does not enable independentBlend");
        return false;
    }
    if (rhi->isFeatureSupported(QRhi::PerRenderTargetBlending))
        return true;
    *reason = QStringLiteral("this device does not report QRhi::PerRenderTargetBlending");
    return false;
}

// ------------------------------------------------------------------------------------------------- controls and counts

void setSkipBlendGate(bool skip) { setControl(g_skipBlendGate, skip); }
bool skipBlendGate() { return g_skipBlendGate.loadAcquire() != 0; }
void setBlendFormatsMissing(bool missing) { setControl(g_blendFormatsMissing, missing); }
bool blendFormatsMissing() { return g_blendFormatsMissing.loadAcquire() != 0; }
void setSampleShadingMissing(bool missing) { setControl(g_sampleShadingMissing, missing); }
bool sampleShadingMissing() { return g_sampleShadingMissing.loadAcquire() != 0; }
void setTransparencyFirstSample(bool first) { setControl(g_transparencyFirstSample, first); }
bool transparencyFirstSample() { return g_transparencyFirstSample.loadAcquire() != 0; }
void setSkipBloomPrime(bool skip) { setControl(g_skipBloomPrime, skip); }
bool skipBloomPrime() { return g_skipBloomPrime.loadAcquire() != 0; }
void setBloomSameTexture(bool same) { setControl(g_bloomSameTexture, same); }
bool bloomSameTexture() { return g_bloomSameTexture.loadAcquire() != 0; }
void setBloomAtTargetOrigin(bool atOrigin) { setControl(g_bloomAtTargetOrigin, atOrigin); }
bool bloomAtTargetOrigin() { return g_bloomAtTargetOrigin.loadAcquire() != 0; }
void setSceneFrameSurface(bool surface) { setControl(g_sceneFrameSurface, surface); }
bool sceneFrameSurface() { return g_sceneFrameSurface.loadAcquire() != 0; }
void setCardTriangle(bool triangle) { setControl(g_cardTriangle, triangle); }
bool cardTriangle() { return g_cardTriangle.loadAcquire() != 0; }
void setSurfaceClearDraw(bool draw) { setControl(g_surfaceClearDraw, draw); }
bool surfaceClearDraw() { return g_surfaceClearDraw.loadAcquire() != 0; }
void setSceneClearDraw(bool draw) { setControl(g_sceneClearDraw, draw); }
bool sceneClearDraw() { return g_sceneClearDraw.loadAcquire() != 0; }
void setSkipStageRelease(bool skip) { setControl(g_skipStageRelease, skip); }
bool skipStageRelease() { return g_skipStageRelease.loadAcquire() != 0; }
void setSkipReadChain(bool skip) { setControl(g_skipReadChain, skip); }
bool skipReadChain() { return g_skipReadChain.loadAcquire() != 0; }
void setStageAllocationFailure(int attempt)
{
    g_stageAllocationFailure.storeRelease(attempt);
    g_controlGeneration.fetchAndAddOrdered(1);
}
void setStageBuildFailure(int attempt)
{
    g_stageBuildFailure.storeRelease(attempt);
    g_controlGeneration.fetchAndAddOrdered(1);
}
static void setDefocusDrawControl(int bit, bool on)
{
    if (on)
        g_timeDefocusDraws.fetchAndOrOrdered(bit);
    else
        g_timeDefocusDraws.fetchAndAndOrdered(~bit);
    g_controlGeneration.fetchAndAddOrdered(1);
}
void setTimeDefocusDraws(bool on) { setDefocusDrawControl(1, on); }
bool timeDefocusDraws() { return (g_timeDefocusDraws.loadAcquire() & 1) != 0; }
void setFlushDefocusDraws(bool on) { setDefocusDrawControl(14, on); }
void setFlushDefocusBoundary(int mark, bool on)
{
    if (mark >= 0 && mark < 3)
        setDefocusDrawControl(2 << mark, on);
}
void setDeclareDefocusExternal(bool on) { setDefocusDrawControl(16, on); }
void setDisableDefocusComputeTracking(bool on) { setDefocusDrawControl(32, on); }
void setSkipDefocusSprites(bool on) { g_skipDefocusSprites.storeRelease(on ? 1 : 0); }
void setDefocusSpritesNoFill(bool on) { g_defocusSpritesNoFill.storeRelease(on ? 1 : 0); }
void setDefocusSpritesUncull(bool on) { g_defocusSpritesUncull.storeRelease(on ? 1 : 0); }
void setDefocusGatherWhole(bool on) { g_defocusGatherWhole.storeRelease(on ? 1 : 0); }

// The sprites' cull needs compute, multi-draw indirect and a non-zero first instance in an indirect command (Vulkan:
// the core's device enables every feature it reports, drawIndirectFirstInstance included). OpenGL keeps the
// instanced draw (its gl_InstanceID leaves the base instance out).
static bool spriteCullAvailable(QRhi *rhi)
{
    if (!rhi || rhi->backend() != QRhi::Vulkan || !rhi->isFeatureSupported(QRhi::Compute)
        || !drawIndirectMultiAvailable(rhi))
        return false;
    const auto *handles = static_cast<const QRhiVulkanNativeHandles *>(rhi->nativeHandles());
    return handles && handles->dev
        && vulkanDeviceFacts(quint64(reinterpret_cast<quintptr>(handles->dev)))
               .value(QStringLiteral("draw_indirect_first_instance")).toBool();
}
quint64 stageControlGeneration() { return g_controlGeneration.loadAcquire(); }

StageCounts stageCounts()
{
    StageCounts c;
    c.bloomChains = g_bloomChains.loadRelaxed();
    c.defocusSteps = g_defocusSteps.loadRelaxed();
    c.textures = g_textures.loadRelaxed();
    c.bytes = g_bytes.loadRelaxed();
    c.pipelines = g_pipelines.loadRelaxed();
    c.buildFailures = g_buildFailures.loadRelaxed();
    c.rebindFailures = g_rebindFailures.loadRelaxed();
    c.objectsCreated = g_objectsCreated.loadRelaxed();
    c.bloomRecords = g_bloomRecords.loadRelaxed();
    c.defocusRecords = g_defocusRecords.loadRelaxed();
    c.transparencyResolves = g_transparencyResolves.loadRelaxed();
    c.generatedMips = g_generatedMips.loadRelaxed();
    c.fallbacks = g_fallbacks.loadRelaxed();
    c.leftBehind = g_leftBehindObjects.loadRelaxed();
    c.recordsTimed = g_stageRecordsTimed.loadRelaxed();
    c.recordNs = g_stageRecordNs.loadRelaxed();
    c.defocusTimed = g_defocusTimed.loadRelaxed();
    c.gatherGpuNs = g_gatherGpuNs.loadRelaxed();
    c.spritesGpuNs = g_spritesGpuNs.loadRelaxed();
    c.defocusTimeSkipped = g_defocusTimeSkipped.loadRelaxed();
    c.defocusFlushes = g_defocusFlushes.loadRelaxed();
    c.defocusExternalPasses = g_defocusExternalPasses.loadRelaxed();
    c.defocusUntrackedPasses = g_defocusUntrackedPasses.loadRelaxed();
    c.environments = g_environments.loadRelaxed();
    c.environmentCopies = g_environmentCopies.loadRelaxed();
    return c;
}

void countStageRecordTime(qint64 recordNs)
{
    g_stageRecordsTimed.fetchAndAddRelaxed(1);
    g_stageRecordNs.fetchAndAddRelaxed(recordNs);
}

int defocusReadLevelCap(const QSize &layer)
{
    // The layer's last level (QRhi's full chain: floor(log2) of the longer side), two above it for the clip's local mean
    // and the sprites' read level + 2. A level made from an odd size is each backend's own generateMips filter (the
    // driver's on OpenGL, which is Python's glGenerateTextureMipmap; a linear blit on Vulkan; GL 4.6 section 8.14.4):
    // judged by rule (b) and reported apart (choice G), as ABI 33's exact mipped targets. N5.6 (28 Nov): a cap at the
    // even-built levels refused Extruded Bubble's zoomed-in worlds (level 5 below aperture ~0.54 at 3840 x 2112, cap 4)
    // and faded the mode out where Python draws them.
    int last = 0;
    for (int m = qMax(layer.width(), layer.height()); m > 1; m >>= 1)
        ++last;
    return qMax(0, last - 2);
}

void countTransparencyResolve() { g_transparencyResolves.fetchAndAddRelaxed(1); }
void countFallback() { g_fallbacks.fetchAndAddRelaxed(1); }
void countGeneratedMips(int count) { g_generatedMips.fetchAndAddRelaxed(count); }

// ------------------------------------------------------------------------------------------------- the draw timer

#ifdef APIENTRY
#define SRPSS_STAGE_GLAPI APIENTRY
#elif defined(_WIN32)
#define SRPSS_STAGE_GLAPI __stdcall
#else
#define SRPSS_STAGE_GLAPI
#endif

// The timeDefocusDraws control (OpenGL): three timestamps a record (before the gather, between, after the sprites) in a
// ring of slots, each read once its last result is available, never waited for.
struct PostStages::DrawTimer
{
    static constexpr int kSlots = 8;
    using GenQueries = void(SRPSS_STAGE_GLAPI *)(int, unsigned int *);
    using DeleteQueries = void(SRPSS_STAGE_GLAPI *)(int, const unsigned int *);
    using QueryCounter = void(SRPSS_STAGE_GLAPI *)(unsigned int, unsigned int);
    using GetQueryObjectiv = void(SRPSS_STAGE_GLAPI *)(unsigned int, unsigned int, int *);
    using GetQueryObjectui64v = void(SRPSS_STAGE_GLAPI *)(unsigned int, unsigned int, quint64 *);
    GenQueries genQueries = nullptr;
    DeleteQueries deleteQueries = nullptr;
    QueryCounter queryCounter = nullptr;
    GetQueryObjectiv getQueryObjectiv = nullptr;
    GetQueryObjectui64v getQueryObjectui64v = nullptr;
    unsigned int names[kSlots * 3] = {};
    bool pending[kSlots] = {};
    int current = -1;                 // the slot this record marks (-1: none free, the record untimed)
    bool usable = false;
};

namespace {
constexpr unsigned int kGlTimestamp = 0x8E28;
constexpr unsigned int kGlQueryResult = 0x8866;
constexpr unsigned int kGlQueryResultAvailable = 0x8867;
} // namespace

void PostStages::markDefocus(QRhiCommandBuffer *cb, int mark)
{
    // mark 0: before the gather (the slots read back first, a free one taken); 1: between; 2: after the sprites.
    if (!m_rhi || m_rhi->backend() != QRhi::OpenGLES2)
        return;
    const int control = m_defocusDrawControl;
    if (!control)
        return;
    // Count only controlled passes, at the existing first mark after beginPass used these same cached flags. The
    // dormant product path already returned above; declaration/tracking-only modes issue neither queries nor calls.
    if (mark == 0) {
        if (m_defocusPassFlags.testFlag(QRhiCommandBuffer::ExternalContent))
            g_defocusExternalPasses.fetchAndAddRelaxed(1);
        if (m_defocusPassFlags.testFlag(QRhiCommandBuffer::DoNotTrackResourcesForCompute))
            g_defocusUntrackedPasses.fetchAndAddRelaxed(1);
    }
    if (!(control & 1)) { // same boundaries as the query mode, no queries or result retrieval
        if (control & (2 << mark)) {
            cb->beginExternal();
            cb->endExternal();
            g_defocusFlushes.fetchAndAddRelaxed(1);
        }
        return;
    }
    if (!m_drawTimer) {
        m_drawTimer = std::make_unique<DrawTimer>();
        QOpenGLContext *context = QOpenGLContext::currentContext();
        DrawTimer &t = *m_drawTimer;
        if (context && !context->isOpenGLES()) {
            t.genQueries = reinterpret_cast<DrawTimer::GenQueries>(context->getProcAddress("glGenQueries"));
            t.deleteQueries = reinterpret_cast<DrawTimer::DeleteQueries>(context->getProcAddress("glDeleteQueries"));
            t.queryCounter = reinterpret_cast<DrawTimer::QueryCounter>(context->getProcAddress("glQueryCounter"));
            t.getQueryObjectiv =
                reinterpret_cast<DrawTimer::GetQueryObjectiv>(context->getProcAddress("glGetQueryObjectiv"));
            t.getQueryObjectui64v =
                reinterpret_cast<DrawTimer::GetQueryObjectui64v>(context->getProcAddress("glGetQueryObjectui64v"));
            t.usable = t.genQueries && t.deleteQueries && t.queryCounter && t.getQueryObjectiv && t.getQueryObjectui64v;
            if (t.usable)
                t.genQueries(DrawTimer::kSlots * 3, t.names);
        }
    }
    DrawTimer &t = *m_drawTimer;
    if (!t.usable)
        return;
    cb->beginExternal(); // QRhi's OpenGL backend issues what it recorded first, so the mark lands in order
    if (mark == 0) {
        for (int s = 0; s < DrawTimer::kSlots; ++s) {
            if (!t.pending[s])
                continue;
            int available = 0;
            t.getQueryObjectiv(t.names[s * 3 + 2], kGlQueryResultAvailable, &available);
            if (!available)
                continue;
            quint64 stamps[3] = {};
            for (int q = 0; q < 3; ++q)
                t.getQueryObjectui64v(t.names[s * 3 + q], kGlQueryResult, &stamps[q]);
            g_gatherGpuNs.fetchAndAddRelaxed(qint64(stamps[1] - stamps[0]));
            g_spritesGpuNs.fetchAndAddRelaxed(qint64(stamps[2] - stamps[1]));
            g_defocusTimed.fetchAndAddRelaxed(1);
            t.pending[s] = false;
        }
        t.current = -1;
        for (int s = 0; s < DrawTimer::kSlots && t.current < 0; ++s)
            t.current = t.pending[s] ? -1 : s;
        if (t.current < 0)
            g_defocusTimeSkipped.fetchAndAddRelaxed(1);
    }
    if (t.current >= 0) {
        t.queryCounter(t.names[t.current * 3 + mark], kGlTimestamp);
        if (mark == 2)
            t.pending[t.current] = true;
    }
    cb->endExternal();
}

void PostStages::releaseDrawTimer()
{
    if (!m_drawTimer)
        return;
    if (m_drawTimer->usable && m_rhi && m_rhi->makeThreadLocalNativeContextCurrent())
        m_drawTimer->deleteQueries(DrawTimer::kSlots * 3, m_drawTimer->names);
    m_drawTimer.reset();
}

// ------------------------------------------------------------------------------------------------- the stages' objects

PostStages::PostStages() = default;

PostStages::~PostStages()
{
    release();
}

void PostStages::count(int textures, qint64 bytes, int chains, int steps)
{
    g_textures.fetchAndAddRelaxed(textures);
    g_bytes.fetchAndAddRelaxed(bytes);
    g_bloomChains.fetchAndAddRelaxed(chains);
    g_defocusSteps.fetchAndAddRelaxed(steps);
}

PostStages::Defocus *PostStages::defocusFor(int pass) const
{
    for (int i = 0; i < m_defocusCount; ++i) {
        if (m_defocus[i] && m_defocus[i]->spec.pass == pass)
            return m_defocus[i].get();
    }
    return nullptr;
}

QRhiTexture *PostStages::glow(const QByteArray &step) const
{
    for (int i = 0; i < m_bloomCount; ++i) {
        if (m_blooms[i] && m_blooms[i]->spec.name == step)
            return m_blooms[i]->levels[0].get();
    }
    return nullptr;
}

void PostStages::countPipelineObjects(int delta)
{
    m_pipelineObjects += delta;
    g_pipelines.fetchAndAddRelaxed(delta);
}

void PostStages::beginBuildAttempts(bool rebinding)
{
    m_failBuild = g_stageBuildFailure.loadAcquire();
    m_buildAttempt = 0;
    m_buildInjected = false;
    m_rebinding = rebinding;
}

void PostStages::noteBuildFailure()
{
    m_buildInjected = true;
    (m_rebinding ? g_rebindFailures : g_buildFailures).fetchAndAddRelaxed(1);
}

void PostStages::releaseBloomPipelines(Bloom &b)
{
    ++m_pipelineReleases;                     // ABI 53: a queued create of the build names none of these any more
    int objects = (b.upAdd ? 1 : 0) + (b.downRest ? 1 : 0) + (b.downFirst ? 1 : 0) + (b.sampler ? 1 : 0);
    b.upAdd.reset();
    b.downRest.reset();
    b.downFirst.reset();
    for (int k = kBloomLevels - 1; k >= 0; --k) {
        objects += (b.up[k] ? 1 : 0) + (b.down[k] ? 1 : 0);
        b.up[k].reset();
        b.down[k].reset();
    }
    b.sampler.reset();
    countPipelineObjects(-objects);
}

void PostStages::releaseBloom(Bloom &b)
{
    // References first, then targets, descriptors and textures; the same subtractor covers partial builds.
    releaseBloomPipelines(b);
    int textures = 0;
    for (int k = kBloomLevels - 1; k >= 0; --k) {
        b.targets[k].reset();
        b.passes[k].reset();
        textures += b.levels[k] ? 1 : 0;
        b.levels[k].reset();
        b.sizes[k] = QSize();
    }
    count(-textures, -b.bytes, textures ? -1 : 0, 0);
    b.bytes = 0;
    b.source = nullptr;
}

void PostStages::releaseDefocusPipelines(Defocus &d)
{
    ++m_pipelineReleases;                     // ABI 53
    const int objects = (d.sprites ? 1 : 0) + (d.gather ? 1 : 0) + (d.clip ? 1 : 0)
        + (d.spriteBindings ? 1 : 0) + (d.gatherBindings ? 1 : 0) + (d.clipBindings ? 1 : 0)
        + (d.linearSampler ? 1 : 0) + (d.mipSampler ? 1 : 0) + (d.cull ? 1 : 0) + (d.cullBindings ? 1 : 0)
        + (d.tiles ? 1 : 0) + (d.gatherTiles ? 1 : 0) + (d.tileBindings ? 1 : 0) + (d.gatherTileBindings ? 1 : 0);
    d.gatherTiles.reset();
    d.tiles.reset();
    d.gatherTileBindings.reset();
    d.tileBindings.reset();
    d.tiled = false;
    d.cull.reset();
    d.cullBindings.reset();
    d.culled = false;
    d.sprites.reset();
    d.gather.reset();
    d.clip.reset();
    d.spriteBindings.reset();
    d.gatherBindings.reset();
    d.clipBindings.reset();
    d.linearSampler.reset();
    d.mipSampler.reset();
    countPipelineObjects(-objects);
}

void PostStages::releaseDefocus(Defocus &d)
{
    releaseDefocusPipelines(d);
    d.belowTarget.reset();
    d.belowPass.reset();
    const bool held = d.below != nullptr;
    d.below.reset();
    d.spriteCommands.reset();
    d.spriteSegments = 0;
    d.tileCommands.reset();
    d.tileList.reset();
    d.tileGroups = QSize();
    count(held ? -1 : 0, -d.bytes, 0, held ? -1 : 0);
    d.bytes = 0;
    d.belowSize = QSize();
    d.colour = nullptr;
    d.circle = nullptr;
}

// ------------------------------------------------------------------------------------------------- N5.2c environments

QRhiTexture *PostStages::environment(const QByteArray &step) const
{
    for (int i = 0; i < m_environmentCount; ++i) {
        if (m_environments[i] && m_environments[i]->spec.name == step && m_environments[i]->size.isValid())
            return m_environments[i]->texture.get();
    }
    return nullptr;
}

void PostStages::releaseEnvironmentPipelines(Environment &e)
{
    ++m_pipelineReleases;                     // ABI 53
    const int objects = (e.pipeline ? 1 : 0) + (e.bindings ? 1 : 0) + (e.sampler ? 1 : 0) + (e.block ? 1 : 0);
    e.pipeline.reset();
    e.bindings.reset();
    e.sampler.reset();
    e.block.reset();
    e.blockWritten = false;
    countPipelineObjects(-objects);
}

void PostStages::releaseEnvironment(Environment &e)
{
    releaseEnvironmentPipelines(e);
    e.chain.release();                        // ABI 36: its bindings name the texture
    e.target.reset();
    e.pass.reset();
    const bool held = e.texture != nullptr;
    e.texture.reset();
    count(held ? -1 : 0, -e.bytes, 0, 0);
    if (held)
        g_environments.fetchAndAddRelaxed(-1);
    e.bytes = 0;
    e.size = QSize();
    e.photo = nullptr;
    e.drawn = false;
    e.drawnPhoto = nullptr;
    e.drawnGeneration = 0;
}

int PostStages::allocationObjects(const Environment &e)
{
    return (e.texture ? 1 : 0) + (e.target ? 1 : 0) + (e.pass ? 1 : 0) + e.chain.bindings; // ABI 36: the chain's
}

QString PostStages::allocationFault() const
{
    return m_allocationInjected ? QStringLiteral(" [harness fail_allocation=%1]").arg(m_failAllocation) : QString();
}

bool PostStages::syncEnvironments(QRhi *rhi, const QList<EnvironmentSpec> &specs, const QList<QRhiTexture *> &photos,
                                  QString *error)
{
    if (m_rhi && m_rhi != rhi)
        release();                            // another QRhi: every object again (a node made again)
    m_rhi = rhi;
    if (specs.size() > kMaxEnvironmentStages || photos.size() != specs.size()) {
        *error = QStringLiteral("a program has at most %1 environment steps").arg(kMaxEnvironmentStages);
        return false;
    }
    // Specs no longer declared (or another program): their objects go (the caller released the pipelines first).
    for (int i = 0; i < kMaxEnvironmentStages; ++i) {
        const bool kept = i < specs.size() && m_environments[i] && m_environments[i]->spec == specs.at(i);
        if (!kept && m_environments[i]) {
            releaseEnvironment(*m_environments[i]);
            m_environments[i].reset();
            ++m_objectGeneration;
        }
    }
    m_environmentCount = int(specs.size());
    for (int i = 0; i < m_environmentCount; ++i) {
        const EnvironmentSpec &spec = specs.at(i);
        if (!m_environments[i]) {
            m_environments[i] = std::make_unique<Environment>();
            m_environments[i]->spec = spec;
        }
        Environment &e = *m_environments[i];
        if (photos.at(i) != e.photo) {
            e.photo = photos.at(i);
            ++m_objectGeneration;             // its bindings name another texture (drawn again: recordEnvironment)
        }
        if (e.texture && e.size == spec.size)
            continue;
        // A spec's size is part of the spec (EnvironmentSpec::operator==): another size is another spec, whose old
        // objects went above, so a held texture here is one whose create failed (retried below at the same size).
        const QByteArray label = QByteArrayLiteral("srpss core environment ") + spec.name;
        if (!e.texture) {
            // Python's copy: RGBA8, a full mip chain (max(size).bit_length() levels); ABI 36: its levels the box
            // kernel's image stores (mip_chain.h), never generateMips.
            e.texture.reset(rhi->newTexture(QRhiTexture::RGBA8, spec.size, 1,
                                            QRhiTexture::RenderTarget | QRhiTexture::MipMapped
                                                | QRhiTexture::UsedWithLoadStore
                                                | QRhiTexture::UsedAsTransferSource));
            e.texture->setName(label);
            count(1, 0, 0, 0);                // the owned wrapper survives a failed create until release
            g_environments.fetchAndAddRelaxed(1);
            g_objectsCreated.fetchAndAddRelaxed(1);
        }
        const qint64 oldBytes = e.bytes;
        const bool ready = createAllocation(e.texture.get());
        e.size = ready ? spec.size : QSize();
        e.bytes = ready ? mippedRgba8Bytes(spec.size) : 0;
        count(0, e.bytes - oldBytes, 0, 0);
        e.drawn = false;                      // a new texture holds no copy
        e.blockWritten = false;               // its uStep follows the size
        if (!ready) {
            *error = QStringLiteral("environment step '%1': its texture could not be created at %2 x %3%4")
                         .arg(QString::fromLatin1(spec.name)).arg(spec.size.width()).arg(spec.size.height())
                         .arg(allocationFault());
            return false;
        }
        // ABI 36: the chain's bindings over this texture (made again with it; the old ones released first by bind).
        QString chainError = QStringLiteral("refused");
        if (!allocationAllowed() || !m_environmentChains.bind(rhi, e.texture.get(), spec.size, &e.chain, &chainError)) {
            *error = QStringLiteral("environment step '%1': its mip chain could not be made: %2%3")
                         .arg(QString::fromLatin1(spec.name), chainError, allocationFault());
            e.chain.release();
            return false;
        }
        if (!e.target) {
            // Every texel is written by the copy (no load, no preserve): level 0 is its render target.
            e.target.reset(rhi->newTextureRenderTarget(
                QRhiTextureRenderTargetDescription(QRhiColorAttachment(e.texture.get()))));
            e.target->setName(label);
            e.pass.reset(e.target->newCompatibleRenderPassDescriptor());
            e.target->setRenderPassDescriptor(e.pass.get());
            g_objectsCreated.fetchAndAddRelaxed(2);
        }
        if (!createAllocation(e.target.get())) {
            *error = QStringLiteral("environment step '%1': its render target could not be created%2")
                         .arg(QString::fromLatin1(spec.name), allocationFault());
            return false;
        }
        ++m_objectGeneration;
    }
    return true;
}

bool PostStages::environmentBindings(Environment &e)
{
    if (!e.texture || !e.photo || !e.sampler || !e.block)
        return false;
    if (!e.bindings) {
        e.bindings.reset(m_rhi->newShaderResourceBindings());
        countPipelineObjects(1);
        e.bindings->setName(QByteArrayLiteral("srpss core environment bindings ") + e.spec.name);
    }
    e.bindings->setBindings({ QRhiShaderResourceBinding::uniformBuffer(0, QRhiShaderResourceBinding::FragmentStage,
                                                                       e.block.get()),
                              QRhiShaderResourceBinding::sampledTexture(1, QRhiShaderResourceBinding::FragmentStage,
                                                                        e.photo, e.sampler.get()) });
    return createBuildResource(e.bindings.get());
}

bool PostStages::recordEnvironment(QRhi *rhi, QRhiCommandBuffer *cb, int pass,
                                   const QRhiCommandBuffer::VertexInput &triangle, quint64 photoGeneration,
                                   QRhiResourceUpdateBatch **pending)
{
    Environment *e = nullptr;
    for (int i = 0; i < m_environmentCount; ++i) {
        if (m_environments[i] && m_environments[i]->spec.pass == pass)
            e = m_environments[i].get();
    }
    if (!e || !e->pipeline || !e->bindings || !e->target || !e->photo || !e->size.isValid() || e->chain.levels == 0)
        return false;
    if (e->drawn && e->drawnPhoto == e->photo && e->drawnGeneration == photoGeneration)
        return false;                         // once per photo: nothing is drawn again at a later record
    QRhiResourceUpdateBatch *updates = *pending ? *pending : rhi->nextResourceUpdateBatch();
    *pending = nullptr;                       // the record's uploads (the photo's among them) before the copy
    if (!e->blockWritten) {
        // Python's uStep (environment.py _copy): a quarter of one copy texel in uv, divided in double, packed as float.
        const float step[4] = { float(0.25 / double(e->size.width())), float(0.25 / double(e->size.height())), 0.0f,
                                0.0f };
        uploadStaticBufferCounted(updates, e->block.get(), step);
        e->blockWritten = true;
    }
    beginPassCounted(cb, e->target.get(), QColor(0, 0, 0, 255), { 1.0f, 0 }, updates);
    setGraphicsPipelineAdopting(cb, e->pipeline.get());
    setViewportAndScissor(cb, QRect(QPoint(), e->size));
    adoptMultisampleSamplerState(e->bindings.get());
    cb->setShaderResources(e->bindings.get());
    cb->setVertexInput(0, 1, &triangle);
    drawCounted(cb, 3);
    endPassCounted(cb);
    // ABI 36: the owned copy's levels by the box kernel, one compute pass a level (Python's PhotoEnvironment dispatches
    // the same text, rendering/gl_programs/mip_chain.py); the photograph itself never gets mip levels here.
    m_environmentChains.record(cb, e->chain);
    e->drawn = true;
    e->drawnPhoto = e->photo;
    e->drawnGeneration = photoGeneration;
    g_environmentCopies.fetchAndAddRelaxed(1);
    return true;
}

bool PostStages::sync(QRhi *rhi, const QList<BloomSpec> &blooms, const QList<DefocusSpec> &defocus,
                      const SceneTargets &targets, QString *error)
{
    // Harness fault injection follows the actual create-failure branches. At rest no create is attempted; with the
    // control off the attempt counter never advances. Destroy also makes a resize fault retire its previous storage.
    // N5.2c audit: the count is the stages' own, continued by syncEnvironments after this sync in the same record.
    m_failAllocation = g_stageAllocationFailure.loadAcquire();
    m_allocationAttempt = 0;
    m_allocationInjected = false;
    const auto create = [this](auto *resource) { return createAllocation(resource); };
    const auto noteFault = [&]() { *error += allocationFault(); };
    if (m_rhi && m_rhi != rhi)
        release();                            // another QRhi: every object again (a node made again)
    m_rhi = rhi;
    // beginExternal requires this declaration. Cached at sync; the dormant product path keeps normal pass flags.
    m_defocusDrawControl = g_timeDefocusDraws.loadAcquire();
    m_defocusPassFlags = {};
    if (rhi->backend() == QRhi::OpenGLES2) {
        if (m_defocusDrawControl & 31) // query/boundary/declaration bits; tracking-only never declares external work
            m_defocusPassFlags |= QRhiCommandBuffer::ExternalContent;
        if (m_defocusDrawControl & 32)
            m_defocusPassFlags |= QRhiCommandBuffer::DoNotTrackResourcesForCompute;
    }
    if (!skipStageRelease())
        releaseLeftBehind(rhi);
    if (blooms.size() > kMaxBloomStages || defocus.size() > kMaxDefocusStages) {
        *error = QStringLiteral("a program has at most %1 bloom and %2 defocus steps").arg(kMaxBloomStages)
                     .arg(kMaxDefocusStages);
        return false;
    }
    // Specs no longer declared (or another program): their objects go (the caller released the pipelines first).
    for (int i = 0; i < kMaxBloomStages; ++i) {
        const bool kept = i < blooms.size() && m_blooms[i] && m_blooms[i]->spec == blooms.at(i);
        if (!kept && m_blooms[i]) {
            releaseBloom(*m_blooms[i]);
            m_blooms[i].reset();
            ++m_objectGeneration;
        }
    }
    m_bloomCount = int(blooms.size());
    for (int i = 0; i < m_bloomCount; ++i) {
        const BloomSpec &spec = blooms.at(i);
        const SceneTargets::Target *source = targets.target(spec.source);
        QRhiTexture *sourceTexture = source && source->ready() ? source->readable(spec.attachment) : nullptr;
        if (!sourceTexture) {
            *error = QStringLiteral("bloom step '%1': its source is not allocated or not readable")
                         .arg(QString::fromLatin1(spec.name));
            return false;
        }
        if (!m_blooms[i]) {
            m_blooms[i] = std::make_unique<Bloom>();
            m_blooms[i]->spec = spec;
        }
        Bloom &b = *m_blooms[i];
        // Python's levels: each max(1, w / 2) of the last, from the source's allocation (post.py BloomChain._allocate).
        QSize sizes[kBloomLevels];
        QSize size = source->allocation;
        for (int k = 0; k < kBloomLevels; ++k) {
            size = QSize(qMax(1, size.width() / 2), qMax(1, size.height() / 2));
            sizes[k] = size;
        }
        bool resized = false;
        for (int k = 0; k < kBloomLevels; ++k)
            resized = resized || sizes[k] != b.sizes[k] || !b.levels[k];
        if (sourceTexture != b.source) {
            b.source = sourceTexture;
            ++m_objectGeneration;             // the first downsample's binding names another texture
        }
        if (!resized)
            continue;
        for (int k = 0; k < kBloomLevels; ++k) {
            const QByteArray label = QByteArrayLiteral("srpss core bloom ") + spec.name + QByteArrayLiteral(" level ")
                + QByteArray::number(k);
            if (!b.levels[k]) {
                b.levels[k].reset(rhi->newTexture(QRhiTexture::RGBA16F, sizes[k], 1,
                                                  QRhiTexture::RenderTarget | QRhiTexture::UsedAsTransferSource));
                b.levels[k]->setName(label);
                // Ownership exists even if create fails. Level 0 is made first, so it owns the chain's one count.
                count(1, 0, k == 0 ? 1 : 0, 0);
                g_objectsCreated.fetchAndAddRelaxed(1);
            } else {
                b.levels[k]->setPixelSize(sizes[k]); // the same object at the new size (bindings follow)
            }
            const qint64 oldBytes = levelBytes(b.sizes[k], 8);
            const bool textureReady = create(b.levels[k].get());
            b.sizes[k] = textureReady ? sizes[k] : QSize();
            const qint64 delta = levelBytes(b.sizes[k], 8) - oldBytes;
            b.bytes += delta;
            count(0, delta, 0, 0);            // before the target create can fail, including a partial resize
            if (!textureReady) {
                *error = QStringLiteral("bloom step '%1': level %2 could not be created at %3 x %4")
                             .arg(QString::fromLatin1(spec.name)).arg(k).arg(sizes[k].width()).arg(sizes[k].height());
                noteFault();
                return false;
            }
            if (!b.targets[k]) {
                // One render target a level, keeping its contents (targets.h rule B): an upsample loads it.
                b.targets[k].reset(rhi->newTextureRenderTarget(
                    QRhiTextureRenderTargetDescription(QRhiColorAttachment(b.levels[k].get())),
                    QRhiTextureRenderTarget::PreserveColorContents));
                b.targets[k]->setName(label);
                b.passes[k].reset(b.targets[k]->newCompatibleRenderPassDescriptor());
                b.targets[k]->setRenderPassDescriptor(b.passes[k].get());
                g_objectsCreated.fetchAndAddRelaxed(2);
            }
            if (!create(b.targets[k].get())) {
                *error = QStringLiteral("bloom step '%1': level %2's render target could not be created")
                             .arg(QString::fromLatin1(spec.name)).arg(k);
                noteFault();
                return false;
            }
        }
        ++m_objectGeneration;
    }
    // The defocus steps: the read level's texture at the near target's allocation and level (D17 choice I).
    for (int i = 0; i < kMaxDefocusStages; ++i) {
        const bool kept = i < defocus.size() && m_defocus[i] && m_defocus[i]->spec.pass == defocus.at(i).pass
            && m_defocus[i]->spec.near == defocus.at(i).near && m_defocus[i]->spec.onto == defocus.at(i).onto;
        if (!kept && m_defocus[i]) {
            releaseDefocus(*m_defocus[i]);
            m_defocus[i].reset();
            ++m_objectGeneration;
        }
    }
    m_defocusCount = int(defocus.size());
    for (int i = 0; i < m_defocusCount; ++i) {
        const DefocusSpec &spec = defocus.at(i);
        const SceneTargets::Target *near = targets.target(spec.near);
        if (!near || !near->ready() || near->decl.colour.size() < 2 || !near->colour[0] || !near->colour[1]) {
            *error = QStringLiteral("defocus step %1: its layer is not allocated").arg(spec.pass);
            return false;
        }
        const QSize layer = near->allocation;
        const int maxLevel = defocusReadLevelCap(layer);
        if (spec.level < 0 || spec.level > maxLevel) {
            // Checked against its resource (the layer's mips): never a read past the layer's chain. A refusal is the
            // content's failure, latched and noted once.
            *error = QStringLiteral("defocus step %1: its read level %2 is outside 0 to %3 at %4 x %5 (the clip and the "
                                    "sprites read two levels deeper, and the layer's chain ends there)")
                         .arg(spec.pass).arg(spec.level).arg(maxLevel).arg(layer.width()).arg(layer.height());
            return false;
        }
        if (!m_defocus[i])
            m_defocus[i] = std::make_unique<Defocus>();
        Defocus &d = *m_defocus[i];
        const QSize below(qMax(1, layer.width() >> spec.level), qMax(1, layer.height() >> spec.level));
        if (d.colour != near->colour[0].get() || d.circle != near->colour[1].get() || d.layerSize != layer) {
            d.colour = near->colour[0].get();
            d.circle = near->colour[1].get();
            if (d.layerSize != layer || !d.tileList)
                sizeGatherTiles(rhi, d, layer);
            d.layerSize = layer;
            ++m_objectGeneration;
        }
        d.spec = spec;
        if (d.below && d.belowSize == below)
            continue;
        const QByteArray label = QByteArrayLiteral("srpss core defocus read level ") + QByteArray::number(spec.pass);
        if (!d.below) {
            d.below.reset(rhi->newTexture(QRhiTexture::RGBA16F, below, 1,
                                          QRhiTexture::RenderTarget | QRhiTexture::UsedAsTransferSource));
            d.below->setName(label);
            count(1, 0, 0, 1);                // the owned wrapper survives a failed texture/target create until release
            g_objectsCreated.fetchAndAddRelaxed(1);
        } else {
            d.below->setPixelSize(below);
        }
        const qint64 oldBytes = d.bytes;
        const bool textureReady = create(d.below.get());
        d.belowSize = textureReady ? below : QSize();
        d.bytes = textureReady ? levelBytes(below, 8) : 0;
        count(0, d.bytes - oldBytes, 0, 0);
        if (!textureReady) {
            *error = QStringLiteral("defocus step %1: its read level's texture could not be created at %2 x %3")
                         .arg(spec.pass).arg(below.width()).arg(below.height());
            noteFault();
            return false;
        }
        // The sprites' cull commands (one a segment of the read level's texels), where the device has the cull;
        // made in place at a new size as the read level is. A failed create leaves the instanced draw (the
        // pipeline's create is a build's queued unit, below).
        if (spriteCullAvailable(rhi)) {
            const quint32 segments = quint32((qint64(below.width()) * below.height() + kSpriteSegment - 1)
                                             / kSpriteSegment);
            const quint32 commandBytes = segments * kIndirectCommandBytes;
            if (!d.spriteCommands) {
                d.spriteCommands.reset(rhi->newBuffer(QRhiBuffer::Static,
                                                      QRhiBuffer::StorageBuffer | QRhiBuffer::IndirectBuffer,
                                                      commandBytes));
                d.spriteCommands->setName(label + QByteArrayLiteral(" sprite commands"));
            } else {
                d.spriteCommands->setSize(commandBytes);
            }
            d.spriteSegments = d.spriteCommands->create() ? segments : 0;
            if (!d.spriteSegments)
                d.spriteCommands.reset();
        }
        if (!d.belowTarget) {
            d.belowTarget.reset(rhi->newTextureRenderTarget(
                QRhiTextureRenderTargetDescription(QRhiColorAttachment(d.below.get())),
                QRhiTextureRenderTarget::PreserveColorContents));
            d.belowTarget->setName(label);
            d.belowPass.reset(d.belowTarget->newCompatibleRenderPassDescriptor());
            d.belowTarget->setRenderPassDescriptor(d.belowPass.get());
            g_objectsCreated.fetchAndAddRelaxed(2);
        }
        if (!create(d.belowTarget.get())) {
            *error = QStringLiteral("defocus step %1: its read level's render target could not be created").arg(spec.pass);
            noteFault();
            return false;
        }
        ++m_objectGeneration;
    }
    return true;
}

// The gather's tile list and commands over a layer of `layer` texels, where the device has the cull and the layer is
// whole tiles (defocus_tiles.comp reads a level whose texels are then exact means). A failed create leaves none: the
// gather draws over the whole frame.
void PostStages::sizeGatherTiles(QRhi *rhi, Defocus &d, const QSize &layer)
{
    d.tileCommands.reset();
    d.tileList.reset();
    d.tileGroups = QSize();
    if (!spriteCullAvailable(rhi) || layer.width() % kGatherTile || layer.height() % kGatherTile)
        return;
    const auto groups = [](int pixels) { return (pixels / kGatherTile + kGatherGroup - 1) / kGatherGroup; };
    const QSize across(groups(layer.width()), groups(layer.height()));
    const quint32 count = quint32(across.width()) * quint32(across.height());
    const QByteArray label = QByteArrayLiteral("srpss core defocus gather ") + QByteArray::number(d.spec.pass);
    RhiOwned<QRhiBuffer> list(rhi->newBuffer(QRhiBuffer::Static, QRhiBuffer::StorageBuffer,
                                             count * quint32(kGatherGroup * kGatherGroup) * quint32(sizeof(quint32))));
    list->setName(label + QByteArrayLiteral(" tiles"));
    RhiOwned<QRhiBuffer> commands(rhi->newBuffer(QRhiBuffer::Static,
                                                 QRhiBuffer::StorageBuffer | QRhiBuffer::IndirectBuffer,
                                                 count * kIndirectCommandBytes));
    commands->setName(label + QByteArrayLiteral(" tile commands"));
    if (!list->create() || !commands->create())
        return;
    d.tileList = std::move(list);
    d.tileCommands = std::move(commands);
    d.tileGroups = across;
}

bool PostStages::bloomBindings(Bloom &b)
{
    for (int k = 0; k < kBloomLevels; ++k) {
        QRhiTexture *source = k == 0 ? b.source : b.levels[k - 1].get();
        if (!source || !b.sampler)
            return false;
        if (!b.down[k]) {
            b.down[k].reset(m_rhi->newShaderResourceBindings());
            countPipelineObjects(1);
            b.down[k]->setName(QByteArrayLiteral("srpss core bloom down bindings"));
            g_objectsCreated.fetchAndAddRelaxed(1);
        }
        b.down[k]->setBindings({ QRhiShaderResourceBinding::sampledTexture(
            1, QRhiShaderResourceBinding::FragmentStage, source, b.sampler.get()) });
        if (!createBuildResource(b.down[k].get()))
            return false;
        if (k == 0)
            continue;
        // up[k] draws into level k - 1 from level k; the harness's control samples the level it draws into (QRhi's
        // "different accesses within the same pass": one texture is tracked whole).
        QRhiTexture *smaller = bloomSameTexture() ? b.levels[k - 1].get() : b.levels[k].get();
        if (!b.up[k]) {
            b.up[k].reset(m_rhi->newShaderResourceBindings());
            countPipelineObjects(1);
            b.up[k]->setName(QByteArrayLiteral("srpss core bloom up bindings"));
            g_objectsCreated.fetchAndAddRelaxed(1);
        }
        b.up[k]->setBindings({ QRhiShaderResourceBinding::sampledTexture(
            1, QRhiShaderResourceBinding::FragmentStage, smaller, b.sampler.get()) });
        if (!createBuildResource(b.up[k].get()))
            return false;
    }
    return true;
}

bool PostStages::defocusBindings(Defocus &d)
{
    if (!d.colour || !d.circle || !d.below || !d.mipSampler || !d.linearSampler || !m_arena)
        return false;
    const auto block = [this](QRhiShaderResourceBinding::StageFlags stages) {
        return QRhiShaderResourceBinding::uniformBufferWithDynamicOffset(0, stages, m_arena, m_defocusBlockBytes);
    };
    const auto conventions = QRhiShaderResourceBinding::uniformBufferWithDynamicOffset(
        kConventionsBinding, QRhiShaderResourceBinding::FragmentStage, m_arena, m_conventionsBytes);
    const auto fragment = QRhiShaderResourceBinding::FragmentStage;
    const auto vertex = QRhiShaderResourceBinding::VertexStage;
    for (RhiOwned<QRhiShaderResourceBindings> *srb : { &d.clipBindings, &d.gatherBindings, &d.spriteBindings }) {
        if (!*srb) {
            srb->reset(m_rhi->newShaderResourceBindings());
            countPipelineObjects(1);
            (*srb)->setName(QByteArrayLiteral("srpss core defocus bindings"));
            g_objectsCreated.fetchAndAddRelaxed(1);
        }
    }
    d.clipBindings->setBindings({ block(fragment), conventions,
        QRhiShaderResourceBinding::sampledTexture(1, fragment, d.colour, d.mipSampler.get()),
        QRhiShaderResourceBinding::sampledTexture(2, fragment, d.circle, d.mipSampler.get()) });
    d.gatherBindings->setBindings({ block(fragment), conventions,
        QRhiShaderResourceBinding::sampledTexture(1, fragment, d.colour, d.mipSampler.get()),
        QRhiShaderResourceBinding::sampledTexture(2, fragment, d.circle, d.mipSampler.get()),
        QRhiShaderResourceBinding::sampledTexture(3, fragment, d.below.get(), d.linearSampler.get()) });
    d.spriteBindings->setBindings({ block(vertex),
        QRhiShaderResourceBinding::sampledTexture(1, vertex, d.colour, d.mipSampler.get()),
        QRhiShaderResourceBinding::sampledTexture(2, vertex, d.circle, d.mipSampler.get()) });
    // The cull's bindings (outside the build's fault ordinal: a failure only leaves the instanced draw).
    if (d.spriteCommands && d.spriteSegments) {
        const auto compute = QRhiShaderResourceBinding::ComputeStage;
        if (!d.cullBindings) {
            d.cullBindings.reset(m_rhi->newShaderResourceBindings());
            countPipelineObjects(1);
            d.cullBindings->setName(QByteArrayLiteral("srpss core defocus sprite cull bindings"));
            g_objectsCreated.fetchAndAddRelaxed(1);
        }
        d.cullBindings->setBindings({ QRhiShaderResourceBinding::uniformBufferWithDynamicOffset(
                                          0, compute, m_arena, m_defocusBlockBytes),
            QRhiShaderResourceBinding::sampledTexture(1, compute, d.colour, d.mipSampler.get()),
            QRhiShaderResourceBinding::sampledTexture(2, compute, d.circle, d.mipSampler.get()),
            QRhiShaderResourceBinding::bufferStore(3, compute, d.spriteCommands.get()) });
        if (!d.cullBindings->create()) {
            d.cullBindings.reset();
            countPipelineObjects(-1);
        }
    }
    // The gather's tiles, the same way: both sets, or neither.
    if (d.tileList && d.tileCommands) {
        const auto compute = QRhiShaderResourceBinding::ComputeStage;
        const auto both = QRhiShaderResourceBinding::VertexStage | QRhiShaderResourceBinding::FragmentStage;
        for (RhiOwned<QRhiShaderResourceBindings> *srb : { &d.tileBindings, &d.gatherTileBindings }) {
            if (!*srb) {
                srb->reset(m_rhi->newShaderResourceBindings());
                countPipelineObjects(1);
                (*srb)->setName(QByteArrayLiteral("srpss core defocus gather tile bindings"));
                g_objectsCreated.fetchAndAddRelaxed(1);
            }
        }
        d.tileBindings->setBindings({ QRhiShaderResourceBinding::uniformBufferWithDynamicOffset(
                                          0, compute, m_arena, m_defocusBlockBytes),
            QRhiShaderResourceBinding::sampledTexture(1, compute, d.colour, d.mipSampler.get()),
            QRhiShaderResourceBinding::sampledTexture(2, compute, d.circle, d.mipSampler.get()),
            QRhiShaderResourceBinding::bufferStore(3, compute, d.tileCommands.get()),
            QRhiShaderResourceBinding::bufferStore(4, compute, d.tileList.get()) });
        d.gatherTileBindings->setBindings({ block(fragment), conventions,
            QRhiShaderResourceBinding::sampledTexture(1, both, d.colour, d.mipSampler.get()),
            QRhiShaderResourceBinding::sampledTexture(2, fragment, d.circle, d.mipSampler.get()),
            QRhiShaderResourceBinding::sampledTexture(3, fragment, d.below.get(), d.linearSampler.get()),
            QRhiShaderResourceBinding::bufferLoad(4, vertex, d.tileList.get()) });
        if (!d.tileBindings->create() || !d.gatherTileBindings->create()) {
            d.tileBindings.reset();
            d.gatherTileBindings.reset();
            countPipelineObjects(-2);
        }
    }
    return createBuildResource(d.clipBindings.get()) && createBuildResource(d.gatherBindings.get())
        && createBuildResource(d.spriteBindings.get());
}

bool PostStages::build(QRhi *rhi, const SceneTargets &targets, const QShader &vs, const QRhiVertexInputLayout &layout,
                       QRhiBuffer *arena, quint32 conventionsBytes, quint32 defocusBlockBytes, QString *reason,
                       int *objects, WarmUnits *warm)
{
    releasePipelines();
    beginBuildAttempts();
    m_arena = arena;
    m_conventionsBytes = conventionsBytes;
    m_defocusBlockBytes = defocusBlockBytes;
    int made = 0;
    const auto created = [&made](bool ok) {
        made += ok ? 1 : 0;
        return ok;
    };
    const auto finish = [&](bool ok) {
        g_objectsCreated.fetchAndAddRelaxed(made);
        *objects += made;
        if (!ok && m_buildInjected)
            *reason += QStringLiteral(" [harness fail_build=%1]").arg(m_failBuild);
        return ok;
    };
    bool ok = true;
    if (m_bloomCount > 0) {
        const QShader downFirst = bloomShader(BloomShader::DownFirst);
        const QShader down = bloomShader(BloomShader::Down);
        const QShader up = bloomShader(BloomShader::Up);
        if (!downFirst.isValid() || !down.isValid() || !up.isValid()) {
            *reason = QStringLiteral("the bloom shaders do not load");
            return finish(false);
        }
        for (int i = 0; ok && i < m_bloomCount; ++i) {
            Bloom &b = *m_blooms[i];
            const QByteArray label = QByteArrayLiteral("srpss core bloom ") + b.spec.name;
            b.sampler.reset(rhi->newSampler(QRhiSampler::Linear, QRhiSampler::Linear, QRhiSampler::None,
                                            QRhiSampler::ClampToEdge, QRhiSampler::ClampToEdge));
            countPipelineObjects(1);
            b.sampler->setName(label + QByteArrayLiteral(" sampler"));
            ok = created(createBuildResource(b.sampler.get())) && bloomBindings(b);
            if (!ok) {
                *reason = QStringLiteral("bloom step '%1': its sampler or bindings could not be created")
                              .arg(QString::fromLatin1(b.spec.name));
                break;
            }
            const auto pipeline = [&](RhiOwned<QRhiGraphicsPipeline> &p, const QShader &fragment,
                                      const QRhiGraphicsPipeline::TargetBlend &blend, const char *name) {
                p.reset(doorGraphicsPipeline(rhi));
                countPipelineObjects(1);
                p->setFlags(QRhiGraphicsPipeline::UsesScissor);
                p->setName(label + QByteArray(name));
                p->setTargetBlends({ blend });
                p->setShaderStages({ { QRhiShaderStage::Vertex, vs }, { QRhiShaderStage::Fragment, fragment } });
                p->setVertexInputLayout(layout);
                p->setCullMode(QRhiGraphicsPipeline::None);
                p->setShaderResourceBindings(b.down[0].get()); // every binding set has this layout
                p->setRenderPassDescriptor(b.passes[0].get()); // every level's render pass is compatible (RGBA16F)
                return created(createOrQueue(p.get(), warm, label + QByteArray(name))); // ABI 53
            };
            ok = pipeline(b.downFirst, downFirst, QRhiGraphicsPipeline::TargetBlend(), " down first")
                && pipeline(b.downRest, down, QRhiGraphicsPipeline::TargetBlend(), " down")
                && pipeline(b.upAdd, up, lightAdded(), " up");
            if (!ok)
                *reason = QStringLiteral("bloom step '%1': its pipelines could not be created")
                              .arg(QString::fromLatin1(b.spec.name));
        }
    }
    if (ok && m_defocusCount > 0) {
        const QShader clip = defocusShader(DefocusShader::Clip);
        const QShader gather = defocusShader(DefocusShader::Gather);
        const QShader spritesVertex = defocusShader(DefocusShader::SpritesVertex);
        const QShader spritesFragment = defocusShader(DefocusShader::SpritesFragment);
        if (!clip.isValid() || !gather.isValid() || !spritesVertex.isValid() || !spritesFragment.isValid()) {
            *reason = QStringLiteral("the defocus shaders do not load");
            return finish(false);
        }
        for (int i = 0; ok && i < m_defocusCount; ++i) {
            Defocus &d = *m_defocus[i];
            const SceneTargets::Target *onto = targets.target(d.spec.onto);
            if (!onto || !onto->ready() || !onto->renderPass) {
                ok = false;
                *reason = QStringLiteral("defocus step %1: its onto target is not allocated").arg(d.spec.pass);
                break;
            }
            const QByteArray label = QByteArrayLiteral("srpss core defocus ") + QByteArray::number(d.spec.pass);
            // Python's layer sampler: LINEAR_MIPMAP_NEAREST min, LINEAR mag, clamped; the read level's: LINEAR.
            d.mipSampler.reset(rhi->newSampler(QRhiSampler::Linear, QRhiSampler::Linear, QRhiSampler::Nearest,
                                               QRhiSampler::ClampToEdge, QRhiSampler::ClampToEdge));
            countPipelineObjects(1);
            d.mipSampler->setName(label + QByteArrayLiteral(" layer sampler"));
            d.linearSampler.reset(rhi->newSampler(QRhiSampler::Linear, QRhiSampler::Linear, QRhiSampler::None,
                                                  QRhiSampler::ClampToEdge, QRhiSampler::ClampToEdge));
            countPipelineObjects(1);
            d.linearSampler->setName(label + QByteArrayLiteral(" read level sampler"));
            ok = created(createBuildResource(d.mipSampler.get())) && created(createBuildResource(d.linearSampler.get()))
                && defocusBindings(d);
            if (!ok) {
                *reason = QStringLiteral("defocus step %1: its samplers or bindings could not be created").arg(d.spec.pass);
                break;
            }
            // Onto the scene: attachment 0 only (the others masked, as the Python renderer's masks leave them).
            const int attachments = int(onto->decl.colour.size());
            QList<QRhiGraphicsPipeline::TargetBlend> over;
            QList<QRhiGraphicsPipeline::TargetBlend> added;
            for (int a = 0; a < attachments; ++a) {
                over.append(a == 0 ? premultipliedOver() : masked());
                added.append(a == 0 ? lightAdded() : masked());
            }
            d.clip.reset(doorGraphicsPipeline(rhi));
            countPipelineObjects(1);
            d.clip->setFlags(QRhiGraphicsPipeline::UsesScissor);
            d.clip->setName(label + QByteArrayLiteral(" clip"));
            d.clip->setTargetBlends({ QRhiGraphicsPipeline::TargetBlend() });
            d.clip->setShaderStages({ { QRhiShaderStage::Vertex, vs }, { QRhiShaderStage::Fragment, clip } });
            d.clip->setVertexInputLayout(layout);
            d.clip->setCullMode(QRhiGraphicsPipeline::None);
            d.clip->setShaderResourceBindings(d.clipBindings.get());
            d.clip->setRenderPassDescriptor(d.belowPass.get());
            ok = created(createOrQueue(d.clip.get(), warm, label + QByteArrayLiteral(" clip"))); // ABI 53
            d.gather.reset(doorGraphicsPipeline(rhi));
            countPipelineObjects(1);
            d.gather->setFlags(QRhiGraphicsPipeline::UsesScissor);
            d.gather->setName(label + QByteArrayLiteral(" gather"));
            d.gather->setTargetBlends(over.cbegin(), over.cend());
            d.gather->setShaderStages({ { QRhiShaderStage::Vertex, vs }, { QRhiShaderStage::Fragment, gather } });
            d.gather->setVertexInputLayout(layout);
            d.gather->setCullMode(QRhiGraphicsPipeline::None);
            d.gather->setSampleCount(onto->samples);
            d.gather->setShaderResourceBindings(d.gatherBindings.get());
            d.gather->setRenderPassDescriptor(onto->renderPass.get());
            ok = ok && created(createOrQueue(d.gather.get(), warm, label + QByteArrayLiteral(" gather")));
            d.sprites.reset(doorGraphicsPipeline(rhi));
            countPipelineObjects(1);
            d.sprites->setFlags(QRhiGraphicsPipeline::UsesScissor);
            d.sprites->setName(label + QByteArrayLiteral(" sprites"));
            d.sprites->setTopology(QRhiGraphicsPipeline::TriangleStrip);
            d.sprites->setTargetBlends(added.cbegin(), added.cend());
            d.sprites->setShaderStages({ { QRhiShaderStage::Vertex, spritesVertex },
                                         { QRhiShaderStage::Fragment, spritesFragment } });
            d.sprites->setVertexInputLayout(QRhiVertexInputLayout()); // the corners from the vertex index
            d.sprites->setCullMode(QRhiGraphicsPipeline::None);
            d.sprites->setSampleCount(onto->samples);
            d.sprites->setShaderResourceBindings(d.spriteBindings.get());
            d.sprites->setRenderPassDescriptor(onto->renderPass.get());
            ok = ok && created(createOrQueue(d.sprites.get(), warm, label + QByteArrayLiteral(" sprites")));
            // The sprites' cull: queued as its siblings are (ABI 53: no pipeline is created in the build), so its
            // create failing is the build's failure as theirs is. A shader that does not load keeps the instanced draw.
            const QShader cullShader = d.cullBindings ? defocusShader(DefocusShader::Cull) : QShader();
            if (ok && cullShader.isValid()) {
                d.cull.reset(doorComputePipeline(rhi));
                countPipelineObjects(1);
                d.cull->setName(label + QByteArrayLiteral(" sprite cull"));
                d.cull->setShaderStage({ QRhiShaderStage::Compute, cullShader });
                d.cull->setShaderResourceBindings(d.cullBindings.get());
                ok = created(createOrQueue(d.cull.get(), warm, label + QByteArrayLiteral(" sprite cull")));
            }
            // The gather's tiles, queued as the cull is: the list's compute, and the gather over the listed quads.
            const QShader tiles = d.tileBindings ? defocusShader(DefocusShader::Tiles) : QShader();
            const QShader tilesVertex = d.tileBindings ? defocusShader(DefocusShader::TilesVertex) : QShader();
            if (ok && tiles.isValid() && tilesVertex.isValid()) {
                d.tiles.reset(doorComputePipeline(rhi));
                countPipelineObjects(1);
                d.tiles->setName(label + QByteArrayLiteral(" gather tiles"));
                d.tiles->setShaderStage({ QRhiShaderStage::Compute, tiles });
                d.tiles->setShaderResourceBindings(d.tileBindings.get());
                ok = created(createOrQueue(d.tiles.get(), warm, label + QByteArrayLiteral(" gather tiles")));
                d.gatherTiles.reset(doorGraphicsPipeline(rhi));
                countPipelineObjects(1);
                d.gatherTiles->setFlags(QRhiGraphicsPipeline::UsesScissor);
                d.gatherTiles->setName(label + QByteArrayLiteral(" gather over tiles"));
                d.gatherTiles->setTopology(QRhiGraphicsPipeline::TriangleStrip);
                d.gatherTiles->setTargetBlends(over.cbegin(), over.cend());
                d.gatherTiles->setShaderStages({ { QRhiShaderStage::Vertex, tilesVertex },
                                                 { QRhiShaderStage::Fragment, gather } });
                d.gatherTiles->setVertexInputLayout(QRhiVertexInputLayout());
                d.gatherTiles->setCullMode(QRhiGraphicsPipeline::None);
                d.gatherTiles->setSampleCount(onto->samples);
                d.gatherTiles->setShaderResourceBindings(d.gatherTileBindings.get());
                d.gatherTiles->setRenderPassDescriptor(onto->renderPass.get());
                ok = ok && created(createOrQueue(d.gatherTiles.get(), warm,
                                                 label + QByteArrayLiteral(" gather over tiles")));
            }
            if (!ok)
                *reason = QStringLiteral("defocus step %1: its pipelines could not be created").arg(d.spec.pass);
        }
    }
    if (ok && m_environmentCount > 0) {
        // N5.2c: each photo environment's copy over its own render pass (the core's triangle, its own uv).
        const QShader copy = environmentShader();
        if (!copy.isValid()) {
            *reason = QStringLiteral("the environment shader does not load");
            return finish(false);
        }
        for (int i = 0; ok && i < m_environmentCount; ++i) {
            Environment &e = *m_environments[i];
            const QByteArray label = QByteArrayLiteral("srpss core environment ") + e.spec.name;
            if (!e.texture || !e.pass || !e.size.isValid()) {
                ok = false;
                *reason = QStringLiteral("environment step '%1': its texture is not allocated")
                              .arg(QString::fromLatin1(e.spec.name));
                break;
            }
            // Python's lent photograph: sampled linearly, clamped, never with mips (environment.py _copy).
            e.sampler.reset(rhi->newSampler(QRhiSampler::Linear, QRhiSampler::Linear, QRhiSampler::None,
                                            QRhiSampler::ClampToEdge, QRhiSampler::ClampToEdge));
            countPipelineObjects(1);
            e.sampler->setName(label + QByteArrayLiteral(" photo sampler"));
            e.block.reset(rhi->newBuffer(QRhiBuffer::Static, QRhiBuffer::UniformBuffer, 16));
            countPipelineObjects(1);
            e.block->setName(label + QByteArrayLiteral(" block"));
            e.blockWritten = false;
            ok = created(createBuildResource(e.sampler.get())) && created(createBuildResource(e.block.get()))
                && environmentBindings(e);
            if (!ok) {
                *reason = QStringLiteral("environment step '%1': its sampler, block or bindings could not be created")
                              .arg(QString::fromLatin1(e.spec.name));
                break;
            }
            e.pipeline.reset(doorGraphicsPipeline(rhi));
            countPipelineObjects(1);
            e.pipeline->setFlags(QRhiGraphicsPipeline::UsesScissor);
            e.pipeline->setName(label + QByteArrayLiteral(" copy"));
            e.pipeline->setTargetBlends({ QRhiGraphicsPipeline::TargetBlend() });
            e.pipeline->setShaderStages({ { QRhiShaderStage::Vertex, vs }, { QRhiShaderStage::Fragment, copy } });
            e.pipeline->setVertexInputLayout(layout);
            e.pipeline->setCullMode(QRhiGraphicsPipeline::None);
            e.pipeline->setShaderResourceBindings(e.bindings.get());
            e.pipeline->setRenderPassDescriptor(e.pass.get());
            ok = created(createOrQueue(e.pipeline.get(), warm, label + QByteArrayLiteral(" copy"))); // ABI 53
            if (!ok)
                *reason = QStringLiteral("environment step '%1': its pipeline could not be created")
                              .arg(QString::fromLatin1(e.spec.name));
            e.drawn = false;                  // a new pipeline draws the copy again (a rebuilt content)
        }
    }
    return finish(ok);
}

QString PostStages::warmFailureNote() const
{
    return m_buildInjected ? QStringLiteral(" [harness fail_build=%1]").arg(m_failBuild) : QString();
}

bool PostStages::rebind(const SceneTargets &targets)
{
    Q_UNUSED(targets);
    beginBuildAttempts(true);
    for (int i = 0; i < m_bloomCount; ++i) {
        if (m_blooms[i] && m_blooms[i]->sampler && !bloomBindings(*m_blooms[i]))
            return false;
    }
    for (int i = 0; i < m_defocusCount; ++i) {
        if (m_defocus[i] && m_defocus[i]->clipBindings && !defocusBindings(*m_defocus[i]))
            return false;
    }
    for (int i = 0; i < m_environmentCount; ++i) {
        // N5.2c: over its photo's current front and its own texture.
        if (m_environments[i] && m_environments[i]->bindings && !environmentBindings(*m_environments[i]))
            return false;
    }
    return true;
}

void PostStages::releasePipelines()
{
    for (int i = 0; i < kMaxBloomStages; ++i) {
        if (m_blooms[i])
            releaseBloomPipelines(*m_blooms[i]);
    }
    for (int i = 0; i < kMaxDefocusStages; ++i) {
        if (m_defocus[i])
            releaseDefocusPipelines(*m_defocus[i]);
    }
    for (int i = 0; i < kMaxEnvironmentStages; ++i) {
        if (m_environments[i])
            releaseEnvironmentPipelines(*m_environments[i]);
    }
    m_arena = nullptr;
}

void PostStages::release()
{
    releasePipelines();
    releaseDrawTimer();                       // before m_rhi goes (its queries are this QRhi's context's)
    if (skipStageRelease() && m_rhi && (m_bloomCount > 0 || m_defocusCount > 0)) {
        // The retirement proof's control: the objects left behind (counted) until a later sync on this QRhi.
        struct Held
        {
            std::unique_ptr<Bloom> blooms[kMaxBloomStages];
            std::unique_ptr<Defocus> defocus[kMaxDefocusStages];
        };
        auto held = std::make_shared<Held>();
        int objects = 0;
        // They leave the stages' counts here (chains, steps, textures, bytes) and are counted as left behind alone, so
        // their release at the later sync settles every count (the retirement proof's audit, 15 Nov).
        for (int i = 0; i < kMaxBloomStages; ++i) {
            if (m_blooms[i]) {
                int textures = 0;
                for (int k = 0; k < kBloomLevels; ++k)
                    textures += m_blooms[i]->levels[k] ? 1 : 0;
                count(-textures, -m_blooms[i]->bytes, textures ? -1 : 0, 0);
            }
            objects += m_blooms[i] ? allocationObjects(*m_blooms[i]) : 0;
            held->blooms[i] = std::move(m_blooms[i]);
        }
        for (int i = 0; i < kMaxDefocusStages; ++i) {
            if (m_defocus[i]) {
                const bool below = m_defocus[i]->below != nullptr;
                count(below ? -1 : 0, -m_defocus[i]->bytes, 0, below ? -1 : 0);
            }
            objects += m_defocus[i] ? allocationObjects(*m_defocus[i]) : 0;
            held->defocus[i] = std::move(m_defocus[i]);
        }
        LeftBehind left;
        left.rhi = m_rhi;
        left.objects = std::static_pointer_cast<void>(held);
        left.count = objects;
        g_leftBehindObjects.fetchAndAddRelaxed(objects);
        QMutexLocker lock(&g_leftBehindMutex);
        g_leftBehind.append(left);
    } else {
        for (int i = 0; i < kMaxBloomStages; ++i) {
            if (m_blooms[i]) {
                releaseBloom(*m_blooms[i]);
                m_blooms[i].reset();
            }
        }
        for (int i = 0; i < kMaxDefocusStages; ++i) {
            if (m_defocus[i]) {
                releaseDefocus(*m_defocus[i]);
                m_defocus[i].reset();
            }
        }
    }
    // N5.2c: the environments are released either way (the skipped-release control holds the bloom and defocus objects
    // its retirement proof was written for).
    for (int i = 0; i < kMaxEnvironmentStages; ++i) {
        if (m_environments[i]) {
            releaseEnvironment(*m_environments[i]);
            m_environments[i].reset();
        }
    }
    m_environmentCount = 0;
    m_environmentChains.release();            // ABI 36: its pipelines (per QRhi)
    m_bloomCount = 0;
    m_defocusCount = 0;
    m_rhi = nullptr;
    m_defocusPassFlags = {};
    m_defocusDrawControl = 0;
    ++m_objectGeneration;
}

int PostStages::allocationObjects(const Bloom &b)
{
    int objects = 0;
    for (int k = 0; k < kBloomLevels; ++k)
        objects += (b.levels[k] ? 1 : 0) + (b.targets[k] ? 1 : 0) + (b.passes[k] ? 1 : 0);
    return objects;
}

int PostStages::allocationObjects(const Defocus &d)
{
    return (d.below ? 1 : 0) + (d.belowTarget ? 1 : 0) + (d.belowPass ? 1 : 0);
}

int PostStages::live() const
{
    int objects = m_pipelineObjects;
    for (int i = 0; i < kMaxBloomStages; ++i) {
        if (!m_blooms[i])
            continue;
        objects += allocationObjects(*m_blooms[i]);
    }
    for (int i = 0; i < kMaxDefocusStages; ++i) {
        if (m_defocus[i])
            objects += allocationObjects(*m_defocus[i]);
    }
    for (int i = 0; i < kMaxEnvironmentStages; ++i) {
        if (m_environments[i])
            objects += allocationObjects(*m_environments[i]);
    }
    return objects;
}

void PostStages::recordBloom(QRhi *rhi, QRhiCommandBuffer *cb, int pass, const QRhiCommandBuffer::VertexInput &triangle,
                             const QRhiCommandBuffer::VertexInput &firstTriangle, QRhiResourceUpdateBatch **pending)
{
    Bloom *b = nullptr;
    for (int i = 0; i < m_bloomCount; ++i) {
        if (m_blooms[i] && m_blooms[i]->spec.pass == pass)
            b = m_blooms[i].get();
    }
    if (!b || !b->downFirst || !b->downRest || !b->upAdd)
        return;
    const bool prime = !skipBloomPrime();
    const auto level = [&](int k, QRhiGraphicsPipeline *pipeline, QRhiShaderResourceBindings *bindings,
                           const QRhiCommandBuffer::VertexInput &input) {
        // Rule C: the level was sampled (or read back) since it was last drawn, and its render pass loads it.
        if (prime)
            primeForLoad(rhi, cb, b->levels[k].get());
        beginPassCounted(cb, b->targets[k].get(), QColor(0, 0, 0, 0), { 1.0f, 0 }, *pending);
        *pending = nullptr;
        setGraphicsPipelineAdopting(cb, pipeline);
        setViewportAndScissor(cb, QRect(QPoint(), b->sizes[k]));
        adoptMultisampleSamplerState(bindings);
        cb->setShaderResources(bindings);
        cb->setVertexInput(0, 1, &input);
        drawCounted(cb, 3);
        endPassCounted(cb);
    };
    // post.py BloomChain.apply: four downsamples (the first with the bright pass, from the item's own pixel: ABI 27),
    // then three upsamples, each added onto the next larger level; the glow is level 0.
    for (int k = 0; k < kBloomLevels; ++k)
        level(k, k == 0 ? b->downFirst.get() : b->downRest.get(), b->down[k].get(), k == 0 ? firstTriangle : triangle);
    for (int k = kBloomLevels - 1; k > 0; --k)
        level(k - 1, b->upAdd.get(), b->up[k].get(), triangle);
    g_bloomRecords.fetchAndAddRelaxed(1);
}

void PostStages::recordDefocusClip(QRhi *rhi, QRhiCommandBuffer *cb, int pass,
                                   const QRhiCommandBuffer::VertexInput &triangle, QRhiResourceUpdateBatch *mips,
                                   quint32 blockOffset, quint32 conventionsOffset)
{
    Defocus *d = defocusFor(pass);
    if (!d || !d->clip) {
        if (mips)
            resourceUpdateCounted(cb, mips);
        return;
    }
    primeForLoad(rhi, cb, d->below.get());
    beginPassCounted(cb, d->belowTarget.get(), QColor(0, 0, 0, 0), { 1.0f, 0 }, mips);
    setGraphicsPipelineAdopting(cb, d->clip.get());
    setViewportAndScissor(cb, QRect(QPoint(), d->belowSize));
    const QRhiCommandBuffer::DynamicOffset offsets[2] = { { 0, blockOffset }, { kConventionsBinding, conventionsOffset } };
    adoptMultisampleSamplerState(d->clipBindings.get());
    cb->setShaderResources(d->clipBindings.get(), 2, offsets);
    cb->setVertexInput(0, 1, &triangle);
    drawCounted(cb, 3);
    endPassCounted(cb);
}

void PostStages::recordDefocusCull(QRhiCommandBuffer *cb, int pass, quint32 blockOffset, bool sprites)
{
    Defocus *d = defocusFor(pass);
    if (!d)
        return;
    d->culled = sprites && d->cull && d->cullBindings && d->spriteCommands && d->spriteSegments
        && !g_defocusSpritesUncull.loadAcquire();
    d->tiled = d->tiles && d->gatherTiles && d->tileBindings && d->gatherTileBindings && d->tileCommands
        && !d->tileGroups.isEmpty() && !g_defocusGatherWhole.loadAcquire();
    if (!d->culled && !d->tiled)
        return;
    beginComputePassCounted(cb);
    const QRhiCommandBuffer::DynamicOffset offset { 0, blockOffset };
    if (d->culled) {
        setComputePipelineAdopting(cb, d->cull.get());
        adoptMultisampleSamplerState(d->cullBindings.get());
        cb->setShaderResources(d->cullBindings.get(), 1, &offset);
        dispatchCounted(cb, int(d->spriteSegments), 1, 1);
    }
    if (d->tiled) {
        setComputePipelineAdopting(cb, d->tiles.get());
        adoptMultisampleSamplerState(d->tileBindings.get());
        cb->setShaderResources(d->tileBindings.get(), 1, &offset);
        dispatchCounted(cb, d->tileGroups.width(), d->tileGroups.height(), 1);
    }
    endComputePassCounted(cb);
}

void PostStages::recordDefocusOnto(QRhiCommandBuffer *cb, int pass, const QRhiCommandBuffer::VertexInput &triangle,
                                   quint32 blockOffset, quint32 conventionsOffset, bool drawSprites, const QRect &scissor)
{
    Defocus *d = defocusFor(pass);
    if (!d || !d->gather || !d->sprites)
        return;
    // Over the layer's whole allocation, which is the onto target's (both surface-sized): the gather adds nothing where
    // the layer is empty (premultiplied over of zero), and the sprites' clip positions are over the layer's size.
    const QRect whole(QPoint(), d->layerSize);
    const QRhiCommandBuffer::DynamicOffset offsets[2] = { { 0, blockOffset }, { kConventionsBinding, conventionsOffset } };
    markDefocus(cb, 0);                       // the harness's timeDefocusDraws control only (OpenGL)
    if (d->tiled) {      // only the tiles the layer's light can reach (none: nothing)
        setGraphicsPipelineAdopting(cb, d->gatherTiles.get());
        setViewportAndScissor(cb, whole, scissor);
        adoptMultisampleSamplerState(d->gatherTileBindings.get());
        cb->setShaderResources(d->gatherTileBindings.get(), 2, offsets);
        drawIndirectCounted(cb, d->tileCommands.get(), 0,
                            quint32(d->tileGroups.width()) * quint32(d->tileGroups.height()), kIndirectCommandBytes);
    } else {
        setGraphicsPipelineAdopting(cb, d->gather.get());
        setViewportAndScissor(cb, whole, scissor);
        adoptMultisampleSamplerState(d->gatherBindings.get());
        cb->setShaderResources(d->gatherBindings.get(), 2, offsets);
        cb->setVertexInput(0, 1, &triangle);
        drawCounted(cb, 3);
    }
    markDefocus(cb, 1);
    // The highlight sprites (Python draws them for a radius of half a pixel or more): one per texel of the read level,
    // exactly that level's texels (the count is the core's, D17 choice I).
    if (drawSprites && !g_skipDefocusSprites.loadAcquire()) {
        const quint32 sprites = quint32(d->belowSize.width()) * quint32(d->belowSize.height());
        setGraphicsPipelineAdopting(cb, d->sprites.get());
        // The no-fill harness control keeps every vertex and discards almost every fragment (1x1 scissor).
        setViewportAndScissor(cb, whole, g_defocusSpritesNoFill.loadAcquire() ? QRect(0, 0, 1, 1) : scissor);
        adoptMultisampleSamplerState(d->spriteBindings.get());
        cb->setShaderResources(d->spriteBindings.get(), 1, offsets);
        if (d->culled)   // the cull's commands: today's instances from each segment's first candidate to its last
            drawIndirectCounted(cb, d->spriteCommands.get(), 0, d->spriteSegments, kIndirectCommandBytes);
        else
            drawCounted(cb, 4, sprites);
    }
    markDefocus(cb, 2);
    d->culled = false;
    d->tiled = false;
    g_defocusRecords.fetchAndAddRelaxed(1);
}

} // namespace srpss_core
