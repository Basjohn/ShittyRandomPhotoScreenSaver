#include "backdrop.h"
#include "frame_work.h"
#include "gl_sampler_state.h"

#include "composite.h"    // windowFramebufferPixels
#include "core_shader_files.h" // shaders/*.{vert,frag}, baked by qsb
#include "pipeline_door.h"
#include "surfaces.h"
#include "rhi_owned.h"

#include <rhi/qrhi.h>
#include <rhi/qshader.h>

#include <QtCore/QElapsedTimer>
#include <QtCore/QJsonArray>
#include <QtGui/QColor>
#include <QtQuick/QQuickWindow>
#include <QtQuick/QSGNode>
#include <QtQuick/QSGTexture>

#include <cstring>

namespace srpss_core {

namespace {

QAtomicInteger<int> g_liveItems { 0 };
QAtomicInteger<int> g_livePyramids { 0 };
QAtomicInteger<int> g_liveResources { 0 };
QAtomicInteger<qint64> g_builds { 0 };

// The Python pyramid's depth and outputs (surface_backdrop.py _LEVELS, _LIGHT_FROM, _HEAVY_FROM): five levels 1/2 to
// 1/32; the light output upsamples level 3 (1/8), the heavy one level 5 (1/32) through one scratch at 1/16.
constexpr int kLevels = 5;
constexpr int kTargets = kLevels + 1;   // the five levels and the heavy chain's scratch
constexpr int kScratch = kLevels;       // its index among the targets
constexpr int kOutputLight = kTargets;  // a pass's destination: the output's level 0
constexpr int kOutputHeavy = kTargets + 1;
constexpr int kSourceLayer = -1;        // a pass's source: the background layer

// A triangle over the whole target in clip space (the Python pyramid's: uv 0 to 2 along its legs, backdrop.vert).
constexpr float kFullTriangle[6] = { -1.0f, -1.0f, 3.0f, -1.0f, -1.0f, 3.0f };

enum class PassKind { Seed = 0, Down = 1, Up = 2 };

// The passes of one build, in the Python pyramid's order (BackdropPipeline.refresh): the blit's level (here the seed),
// the four downsamples, the light output, then the heavy chain up. Data, not code: one triangle, one block, one sampler.
struct PassSpec
{
    PassKind kind;
    int source;      // a target index, or kSourceLayer
    int destination; // a target index, or kOutputLight / kOutputHeavy
};
constexpr PassSpec kPasses[] = {
    { PassKind::Seed, kSourceLayer, 0 },
    { PassKind::Down, 0, 1 },
    { PassKind::Down, 1, 2 },
    { PassKind::Down, 2, 3 },
    { PassKind::Down, 3, 4 },
    { PassKind::Up, 2, kOutputLight },  // _LIGHT_FROM: 1/8 -> output level 0 (1/4)
    { PassKind::Up, 4, kScratch },      // _HEAVY_FROM: 1/32 -> the scratch (1/16)
    { PassKind::Up, kScratch, kOutputHeavy }, // -> output level 1 (1/8)
};
constexpr int kPassCount = int(sizeof(kPasses) / sizeof(kPasses[0]));

// Objects per part (liveResources): a target (texture, render target, pass descriptor); the output (texture, two level
// targets and their descriptors); the shared ones (vertices, sampler, the clear bindings, four pipelines); per pass a
// block and its bindings.
constexpr int kTargetObjects = 3;
constexpr int kOutputObjects = 5;
constexpr int kSharedObjects = 7;
constexpr int kPassObjects = 2;

// The pass block's members, at the offsets the baked shaders reflect (N0.3 rule 5: never hand-computed). A member a
// stage leaves unread may be missing from its reflection, so each shader fills what another did not.
struct BlockOffsets
{
    int halfPixel = -1;
    int seedWindow = -1;
    int seedLayer = -1;
    int size = 0;
    bool valid() const { return halfPixel >= 0 && seedWindow >= 0 && seedLayer >= 0 && size >= 48; }
};

void reflectOffsets(const QShader &shader, BlockOffsets *out)
{
    const QList<QShaderDescription::UniformBlock> blocks = shader.description().uniformBlocks();
    for (const QShaderDescription::UniformBlock &block : blocks) {
        if (block.binding != 0)
            continue;
        out->size = qMax(out->size, block.size);
        for (const QShaderDescription::BlockVariable &member : block.members) {
            if (member.name == QByteArrayLiteral("uHalfPixel"))
                out->halfPixel = member.offset;
            else if (member.name == QByteArrayLiteral("uSeedWindow"))
                out->seedWindow = member.offset;
            else if (member.name == QByteArrayLiteral("uSeedLayer"))
                out->seedLayer = member.offset;
        }
    }
}

void putVec4(QByteArray *bytes, int offset, float x, float y, float z, float w)
{
    const float v[4] = { x, y, z, w };
    if (offset >= 0 && offset + 16 <= bytes->size())
        std::memcpy(bytes->data() + offset, v, sizeof(v));
}

// A readback whose QRhi has not completed it when its pyramid goes stays here (the QRhi writes into it), and goes once
// complete (the next pyramid's readback or construction looks).
} // namespace

QString backdropLevelName(BackdropLevel level)
{
    switch (level) {
    case BackdropLevel::Half:
        return QStringLiteral("half");
    case BackdropLevel::Quarter:
        return QStringLiteral("quarter");
    case BackdropLevel::Eighth:
        return QStringLiteral("eighth");
    case BackdropLevel::Sixteenth:
        return QStringLiteral("sixteenth");
    case BackdropLevel::ThirtySecond:
        return QStringLiteral("thirty_second");
    case BackdropLevel::Scratch:
        return QStringLiteral("scratch");
    case BackdropLevel::Light:
        return QStringLiteral("light");
    case BackdropLevel::Heavy:
        return QStringLiteral("heavy");
    case BackdropLevel::Count:
        break;
    }
    return QStringLiteral("unknown");
}

QList<QSize> backdropPyramidSizes(const QSize &window)
{
    QList<QSize> sizes;
    int w = window.width();
    int h = window.height();
    for (int i = 0; i < kLevels; ++i) {
        w = qMax(1, w / 2);
        h = qMax(1, h / 2);
        sizes.append(QSize(w, h));
    }
    return sizes;
}

// ------------------------------------------------------------------------------------------------- the readback

struct BackdropPyramid::Readback
{
    QRhiReadbackResult results[int(BackdropLevel::Count)];
    QAtomicInteger<int> pending { 0 };
    bool started = false;
    bool done() const { return started && pending.loadAcquire() == 0; }
};

// ------------------------------------------------------------------------------------------------- the pyramid

struct BackdropPyramid::Resources
{
    QRhi *rhi = nullptr;
    ColorTarget targets[kTargets];
    RhiOwned<QRhiTexture> output;
    RhiOwned<QRhiRenderPassDescriptor> outputPass[2];
    RhiOwned<QRhiTextureRenderTarget> outputTarget[2];
    RhiOwned<QRhiBuffer> vertices;
    RhiOwned<QRhiSampler> sampler;
    RhiOwned<QRhiShaderResourceBindings> clearBindings;
    RhiOwned<QRhiGraphicsPipeline> pipelines[3]; // PassKind
    RhiOwned<QRhiGraphicsPipeline> clearPipeline;
    RhiOwned<QRhiBuffer> blocks[kPassCount];
    RhiOwned<QRhiShaderResourceBindings> bindings[kPassCount];
    BlockOffsets offsets;
    const QRhiTexture *seedSource = nullptr; // the layer texture the seed's bindings name
    bool staticUploaded = false;
    QByteArray blockKey;                     // what the blocks hold (sizes, origin, rows, dimming)
};

BackdropPyramid::BackdropPyramid()
{
    g_livePyramids.fetchAndAddRelaxed(1);
}

BackdropPyramid::~BackdropPyramid()
{
    release();
    {
        QMutexLocker lock(&m_mutex);
        m_readback.reset();                   // one QRhi still writes into is kept until done (keepReadbackUntilDone)
    }
    g_livePyramids.fetchAndAddRelaxed(-1);
}

int BackdropPyramid::livePyramids()
{
    return g_livePyramids.loadRelaxed();
}

int BackdropPyramid::liveResourcesTotal()
{
    return g_liveResources.loadRelaxed();
}

void BackdropPyramid::setLive(int count)
{
    const int before = m_live.fetchAndStoreRelaxed(count);
    g_liveResources.fetchAndAddRelaxed(count - before);
}

QRhiTexture *BackdropPyramid::output() const
{
    return m_res ? m_res->output.get() : nullptr;
}

QSize BackdropPyramid::outputSize() const
{
    return (m_res && m_res->output) ? m_res->output->pixelSize() : QSize();
}

bool BackdropPyramid::sync(QRhi *rhi, const QSize &window, const BackdropRequest &request, QString *error)
{
    if (request.parked) {
        release();
        m_request = request;
        return true;
    }
    QString reason;
    if (m_res && m_res->rhi != rhi)
        release(); // another QRhi (a scene graph made again): everything again
    if (!m_res)
        reason = QStringLiteral("made");
    else if (m_request.parked)
        reason = QStringLiteral("woken");
    if (request.dimmingKeep != m_request.dimmingKeep)
        reason = QStringLiteral("dimming");
    if (request.builds != m_request.builds)
        reason = QStringLiteral("asked");
    if (request.readbacks != m_request.readbacks)
        reason = QStringLiteral("readback");
    m_request = request;
    if (window.isValid() && !window.isEmpty())
        m_syncWindow = window;
    if (!rhi || !m_syncWindow.isValid() || m_syncWindow.isEmpty())
        return true; // nothing to size from yet: made at a later sync
    if (!m_res) {
        auto res = std::make_unique<Resources>();
        res->rhi = rhi;
        m_res = std::move(res);
        m_window = QSize();
    }
    if (!ensure(rhi, error))
        return false;
    if (!reason.isEmpty()) {
        m_wanting.storeRelease(1);
        QMutexLocker lock(&m_mutex);
        m_lastReason = reason;
    }
    return true;
}

bool BackdropPyramid::ensure(QRhi *rhi, QString *error)
{
    Resources &r = *m_res;
    if (!r.vertices) {
        // The shared objects: made once, kept across sizes.
        const QShader vs = shaderFrom(backdrop_vert_qsb, backdrop_vert_qsb_size);
        const QShader shaders[3] = { shaderFrom(backdrop_seed_frag_qsb, backdrop_seed_frag_qsb_size),
                                     shaderFrom(backdrop_down_frag_qsb, backdrop_down_frag_qsb_size),
                                     shaderFrom(backdrop_up_frag_qsb, backdrop_up_frag_qsb_size) };
        const QShader clear = shaderFrom(clear_frag_qsb, clear_frag_qsb_size);
        if (!vs.isValid() || !clear.isValid() || !shaders[0].isValid() || !shaders[1].isValid()
            || !shaders[2].isValid()) {
            *error = QStringLiteral("the backdrop's baked shaders are not valid");
            release();
            return false;
        }
        BlockOffsets offsets;
        for (const QShader &s : shaders)
            reflectOffsets(s, &offsets);
        if (!offsets.valid()) {
            *error = QStringLiteral("the backdrop pass block does not reflect its members");
            release();
            return false;
        }
        r.offsets = offsets;
        r.vertices.reset(rhi->newBuffer(QRhiBuffer::Immutable, QRhiBuffer::VertexBuffer, sizeof(kFullTriangle)));
        r.vertices->setName(QByteArrayLiteral("srpss core backdrop vertices"));
        r.sampler.reset(rhi->newSampler(QRhiSampler::Linear, QRhiSampler::Linear, QRhiSampler::None,
                                        QRhiSampler::ClampToEdge, QRhiSampler::ClampToEdge));
        r.sampler->setName(QByteArrayLiteral("srpss core backdrop sampler"));
        r.clearBindings.reset(rhi->newShaderResourceBindings());
        r.clearBindings->setName(QByteArrayLiteral("srpss core backdrop clear bindings"));
        if (!r.vertices->create() || !r.sampler->create() || !r.clearBindings->create()) {
            *error = QStringLiteral("the backdrop's buffers could not be created");
            release();
            return false;
        }
        for (int i = 0; i < kPassCount; ++i) {
            r.blocks[i].reset(rhi->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, quint32(offsets.size)));
            r.blocks[i]->setName(QByteArrayLiteral("srpss core backdrop pass block ") + QByteArray::number(i));
            if (!r.blocks[i]->create()) {
                *error = QStringLiteral("the backdrop's pass blocks could not be created");
                release();
                return false;
            }
        }
        m_window = QSize();
        if (!makeTargets(error))
            return false;
        // The pipelines, against the first level's pass descriptor (every target is RGBA8 and keeps its contents, so
        // every pass descriptor is compatible) and a down pass's bindings as the layout (every pass's is the same).
        const QShader stages[3] = { shaders[0], shaders[1], shaders[2] };
        QRhiVertexInputLayout layout;
        layout.setBindings({ { quint32(2 * sizeof(float)) } });
        layout.setAttributes({ { 0, 0, QRhiVertexInputAttribute::Float2, 0 } });
        const char *names[3] = { "seed", "down", "up" };
        for (int k = 0; k < 3; ++k) {
            r.pipelines[k].reset(doorGraphicsPipeline(rhi));
            r.pipelines[k]->setName(QByteArrayLiteral("srpss core backdrop ") + names[k]);
            r.pipelines[k]->setTargetBlends({ QRhiGraphicsPipeline::TargetBlend() }); // blending off: every texel
            r.pipelines[k]->setShaderStages({ { QRhiShaderStage::Vertex, vs }, { QRhiShaderStage::Fragment, stages[k] } });
            r.pipelines[k]->setVertexInputLayout(layout);
            r.pipelines[k]->setCullMode(QRhiGraphicsPipeline::None);
            r.pipelines[k]->setShaderResourceBindings(r.bindings[1].get());
            r.pipelines[k]->setRenderPassDescriptor(r.targets[0].renderPass.get());
            if (!createPipeline(r.pipelines[k].get())) {
                *error = QStringLiteral("the backdrop's %1 pipeline could not be created").arg(QLatin1String(names[k]));
                release();
                return false;
            }
        }
        r.clearPipeline.reset(doorGraphicsPipeline(rhi));
        r.clearPipeline->setName(QByteArrayLiteral("srpss core backdrop clear"));
        r.clearPipeline->setTargetBlends({ QRhiGraphicsPipeline::TargetBlend() });
        r.clearPipeline->setShaderStages({ { QRhiShaderStage::Vertex, vs }, { QRhiShaderStage::Fragment, clear } });
        r.clearPipeline->setVertexInputLayout(layout);
        r.clearPipeline->setCullMode(QRhiGraphicsPipeline::None);
        r.clearPipeline->setShaderResourceBindings(r.clearBindings.get());
        r.clearPipeline->setRenderPassDescriptor(r.targets[0].renderPass.get());
        if (!createPipeline(r.clearPipeline.get())) {
            *error = QStringLiteral("the backdrop's clear pipeline could not be created");
            release();
            return false;
        }
        setLive(kSharedObjects + kTargets * kTargetObjects + kOutputObjects + kPassCount * kPassObjects);
        return true;
    }
    return makeTargets(error);
}

bool BackdropPyramid::makeTargets(QString *error)
{
    // The levels for m_syncWindow (the window framebuffer the item's sync read; record follows the layer's own reading
    // of it). The same objects at a new size, so the pass descriptors and pipelines stay and Qt Quick's bindings of the
    // output follow its generation (the Surface pattern).
    Resources &r = *m_res;
    const QSize window = m_syncWindow;
    if (window == m_window && r.output)
        return true;
    QRhi *rhi = r.rhi;
    const QList<QSize> sizes = backdropPyramidSizes(window);
    QSize targetSizes[kTargets];
    for (int i = 0; i < kLevels; ++i)
        targetSizes[i] = sizes.at(i);
    targetSizes[kScratch] = sizes.at(3); // the heavy chain's one scratch, 1/16 (the Python _scratch)
    for (int i = 0; i < kTargets; ++i) {
        ColorTarget &t = r.targets[i];
        if (!t.isValid()) {
            if (!createColorTarget(rhi, targetSizes[i],
                                   QByteArrayLiteral("srpss core backdrop ")
                                       + backdropLevelName(BackdropLevel(i)).toLatin1(),
                                   &t, error)) {
                release();
                return false;
            }
            continue;
        }
        t.texture->setPixelSize(targetSizes[i]);
        if (!t.texture->create() || !t.renderTarget->create()) {
            *error = QStringLiteral("a backdrop level could not be resized");
            release();
            return false;
        }
        t.generation = nextTargetGeneration();
    }
    // The output: level 0 the light blur at 1/4, level 1 the heavy at 1/8 (QRhi's mip sizes halve and floor as the
    // Python levels do). Sampled by Qt Quick (MaterialSurface), read back by the harness.
    if (!r.output) {
        r.output.reset(rhi->newTexture(QRhiTexture::RGBA8, sizes.at(1), 1,
                                       QRhiTexture::RenderTarget | QRhiTexture::MipMapped
                                           | QRhiTexture::UsedAsTransferSource));
        r.output->setName(QByteArrayLiteral("srpss core backdrop output"));
        if (!r.output->create()) {
            *error = QStringLiteral("the backdrop output could not be created");
            release();
            return false;
        }
        for (int level = 0; level < 2; ++level) {
            QRhiColorAttachment attachment(r.output.get());
            attachment.setLevel(level);
            r.outputTarget[level].reset(rhi->newTextureRenderTarget(QRhiTextureRenderTargetDescription(attachment),
                                                                    QRhiTextureRenderTarget::PreserveColorContents));
            r.outputTarget[level]->setName(QByteArrayLiteral("srpss core backdrop output level ")
                                           + QByteArray::number(level));
            r.outputPass[level].reset(r.outputTarget[level]->newCompatibleRenderPassDescriptor());
            r.outputTarget[level]->setRenderPassDescriptor(r.outputPass[level].get());
            if (!r.outputTarget[level]->create()) {
                *error = QStringLiteral("the backdrop output's level %1 target could not be created").arg(level);
                release();
                return false;
            }
        }
    } else {
        r.output->setPixelSize(sizes.at(1));
        if (!r.output->create() || !r.outputTarget[0]->create() || !r.outputTarget[1]->create()) {
            *error = QStringLiteral("the backdrop output could not be resized");
            release();
            return false;
        }
    }
    // Every pass's bindings but the seed's (made at the first build, over the layer): its source and its block.
    for (int i = 0; i < kPassCount; ++i) {
        const PassSpec &p = kPasses[i];
        if (p.source == kSourceLayer)
            continue;
        if (!r.bindings[i])
            r.bindings[i].reset(rhi->newShaderResourceBindings());
        r.bindings[i]->setName(QByteArrayLiteral("srpss core backdrop pass bindings ") + QByteArray::number(i));
        r.bindings[i]->setBindings({
            QRhiShaderResourceBinding::uniformBuffer(0, QRhiShaderResourceBinding::FragmentStage, r.blocks[i].get()),
            QRhiShaderResourceBinding::sampledTexture(1, QRhiShaderResourceBinding::FragmentStage,
                                                      r.targets[p.source].texture.get(), r.sampler.get()) });
        if (!r.bindings[i]->create()) {
            *error = QStringLiteral("the backdrop's pass %1 bindings could not be created").arg(i);
            release();
            return false;
        }
    }
    m_window = window;
    m_builtFrom = 0;
    m_outputClear = false;  // the resized output's texels are not known: cleared or built at the next record
    m_res->blockKey.clear();
    m_wanting.storeRelease(1);
    QMutexLocker lock(&m_mutex);
    m_lastReason = QStringLiteral("sized %1 x %2").arg(window.width()).arg(window.height());
    return true;
}

bool BackdropPyramid::needsRecord(const Surface *source) const
{
    if (!m_res || m_request.parked || !m_res->output)
        return false;
    if (wanting())
        return true;
    const quint64 drawn = source ? source->drawnGeneration() : 0;
    if (drawn == 0)
        return !m_outputClear;
    return drawn != m_builtFrom;
}

void BackdropPyramid::writeBlocks(QRhiResourceUpdateBatch *updates, const QSize &layer, const QPoint &origin)
{
    Resources &r = *m_res;
    const bool rowsUp = r.rhi->isYUpInFramebuffer();
    QByteArray key;
    {
        const double values[8] = { double(m_window.width()), double(m_window.height()), double(layer.width()),
                                   double(layer.height()), double(origin.x()), double(origin.y()),
                                   rowsUp ? 1.0 : 0.0, m_request.dimmingKeep };
        key = QByteArray(reinterpret_cast<const char *>(values), int(sizeof(values)));
    }
    if (key == r.blockKey)
        return;
    r.blockKey = key;
    const QList<QSize> sizes = backdropPyramidSizes(m_window);
    for (int i = 0; i < kPassCount; ++i) {
        const PassSpec &p = kPasses[i];
        QSize destination;
        if (p.destination == kOutputLight)
            destination = sizes.at(1);
        else if (p.destination == kOutputHeavy)
            destination = sizes.at(2);
        else if (p.destination == kScratch)
            destination = sizes.at(3);
        else
            destination = sizes.at(p.destination);
        QByteArray block(r.offsets.size, '\0');
        // The Python _half_pixel: half a texel of the pass's TARGET.
        putVec4(&block, r.offsets.halfPixel, float(0.5 / destination.width()), float(0.5 / destination.height()),
                0.0f, 0.0f);
        putVec4(&block, r.offsets.seedWindow, float(m_window.width()), float(m_window.height()), float(origin.x()),
                float(origin.y()));
        putVec4(&block, r.offsets.seedLayer, float(layer.width()), float(layer.height()), rowsUp ? 1.0f : 0.0f,
                float(m_request.dimmingKeep));
        updateDynamicBufferCounted(updates, r.blocks[i].get(), 0, quint32(block.size()), block.constData());
    }
    QMutexLocker lock(&m_mutex);
    m_lastLayer = layer;
    m_lastOrigin = origin;
    m_rowsUp = rowsUp;
}

bool BackdropPyramid::clearOutput(QRhi *rhi, QRhiCommandBuffer *cb, QString *error)
{
    Resources &r = *m_res;
    QRhiResourceUpdateBatch *updates = rhi->nextResourceUpdateBatch();
    if (!r.staticUploaded) {
        uploadStaticBufferCounted(updates, r.vertices.get(), kFullTriangle);
        r.staticUploaded = true;
    }
    primeForLoad(rhi, cb, QList<QRhiTexture *> { r.output.get() });
    const QRhiCommandBuffer::VertexInput input(r.vertices.get(), 0);
    for (int level = 0; level < 2; ++level) {
        const QSize size = r.outputTarget[level]->pixelSize();
        beginPassCounted(cb, r.outputTarget[level].get(), QColor(0, 0, 0, 0), { 1.0f, 0 },
                         level == 0 ? updates : nullptr);
        setGraphicsPipelineAdopting(cb, r.clearPipeline.get());
        cb->setViewport(QRhiViewport(0, 0, float(size.width()), float(size.height())));
        adoptMultisampleSamplerState(r.clearBindings.get());
        cb->setShaderResources(r.clearBindings.get());
        cb->setVertexInput(0, 1, &input);
        drawCounted(cb, 3);
        endPassCounted(cb);
    }
    Q_UNUSED(error);
    m_outputClear = true;
    QMutexLocker lock(&m_mutex);
    ++m_clears;
    return true;
}

bool BackdropPyramid::record(QRhi *rhi, QRhiCommandBuffer *cb, const Surface *source, bool *recorded, QString *error)
{
    *recorded = false;
    if (!m_res || m_request.parked || !m_res->output)
        return true;
    if (m_res->rhi != rhi || !cb) {
        *error = QStringLiteral("the backdrop is recorded on another QRhi, or with no command buffer");
        return false;
    }
    // The window as the layer's own sync read it this frame (the item's sync may not have run since a resize).
    const QSize layerWindow = source ? source->windowPixels() : QSize();
    if (layerWindow.isValid() && !layerWindow.isEmpty() && layerWindow != m_window) {
        m_syncWindow = layerWindow;
        if (!makeTargets(error))
            return false;
    }
    const bool wanted = m_wanting.fetchAndStoreOrdered(0) != 0;
    const quint64 drawn = source ? source->drawnGeneration() : 0;
    const bool becameReady = !ready();
    if (drawn == 0 || !source->texture()) {
        // The layer holds no frame (none yet, cleared, released): the cards stay Normal (transparent output).
        if (!m_outputClear) {
            clearOutput(rhi, cb, error);
            *recorded = true;
            m_builtFrom = 0;
            QMutexLocker lock(&m_mutex);
            m_lastReason = QStringLiteral("cleared: the window has no background layer frame");
        }
        if (becameReady && m_outputClear) {
            m_ready.storeRelease(1);
            if (m_listener)
                m_listener->outputReady();
        }
        return true;
    }
    if (!wanted && drawn == m_builtFrom)
        return true;

    QElapsedTimer timer;
    timer.start();
    Resources &r = *m_res;
    QRhiTexture *layerTexture = source->texture();
    const QSize layer = layerTexture->pixelSize();
    // The seed's bindings over the layer's texture (another texture object: made again; the same one resized: QRhi
    // follows its generation).
    if (!r.bindings[0] || r.seedSource != layerTexture) {
        if (!r.bindings[0]) {
            r.bindings[0].reset(rhi->newShaderResourceBindings());
            r.bindings[0]->setName(QByteArrayLiteral("srpss core backdrop seed bindings"));
        }
        r.bindings[0]->setBindings({
            QRhiShaderResourceBinding::uniformBuffer(0, QRhiShaderResourceBinding::FragmentStage, r.blocks[0].get()),
            QRhiShaderResourceBinding::sampledTexture(1, QRhiShaderResourceBinding::FragmentStage, layerTexture,
                                                      r.sampler.get()) });
        if (!r.bindings[0]->create()) {
            *error = QStringLiteral("the backdrop's seed bindings could not be created");
            r.seedSource = nullptr;
            return false;
        }
        r.seedSource = layerTexture;
    }
    QRhiResourceUpdateBatch *updates = rhi->nextResourceUpdateBatch();
    if (!r.staticUploaded) {
        uploadStaticBufferCounted(updates, r.vertices.get(), kFullTriangle);
        r.staticUploaded = true;
    }
    writeBlocks(updates, layer, source->origin());
    // Rule C: every target this build writes, primed for its load in one block (Qt Quick and the last build sampled
    // them; a readback left them as transfer sources).
    QList<QRhiTexture *> written;
    for (const ColorTarget &t : r.targets)
        written.append(t.texture.get());
    written.append(r.output.get());
    primeForLoad(rhi, cb, written);

    QRhiResourceUpdateBatch *readbacks = nullptr;
    const bool readback = m_request.readbacks != m_readbacksDone;
    if (readback) {
        readbacks = rhi->nextResourceUpdateBatch();
        startReadback(rhi, readbacks);
        m_readbacksDone = m_request.readbacks;
    }
    const QRhiCommandBuffer::VertexInput input(r.vertices.get(), 0);
    for (int i = 0; i < kPassCount; ++i) {
        const PassSpec &p = kPasses[i];
        QRhiRenderTarget *target = p.destination == kOutputLight   ? r.outputTarget[0].get()
                                   : p.destination == kOutputHeavy ? r.outputTarget[1].get()
                                                                   : r.targets[p.destination].renderTarget.get();
        const QSize size = target->pixelSize();
        beginPassCounted(cb, target, QColor(0, 0, 0, 0), { 1.0f, 0 }, i == 0 ? updates : nullptr);
        setGraphicsPipelineAdopting(cb, r.pipelines[int(p.kind)].get());
        cb->setViewport(QRhiViewport(0, 0, float(size.width()), float(size.height())));
        adoptMultisampleSamplerState(r.bindings[i].get());
        cb->setShaderResources(r.bindings[i].get());
        cb->setVertexInput(0, 1, &input);
        drawCounted(cb, 3);
        endPassCounted(cb, i == kPassCount - 1 ? readbacks : nullptr);
    }
    m_builtFrom = drawn;
    m_outputClear = false;
    *recorded = true;
    g_builds.fetchAndAddRelaxed(1);
    {
        QMutexLocker lock(&m_mutex);
        ++m_builds;
        m_buildNs = timer.nsecsElapsed();
        if (!wanted)
            m_lastReason = QStringLiteral("the layer drew a new frame");
        m_error.clear();
    }
    if (becameReady) {
        m_ready.storeRelease(1);
        if (m_listener)
            m_listener->outputReady();
    }
    return true;
}

void BackdropPyramid::startReadback(QRhi *rhi, QRhiResourceUpdateBatch *updates)
{
    Q_UNUSED(rhi);
    Resources &r = *m_res;
    auto set = std::make_shared<Readback>();
    Readback *raw = set.get();
    const int count = int(BackdropLevel::Count);
    set->pending.storeRelaxed(count);
    set->started = true;
    for (int i = 0; i < count; ++i) {
        raw->results[i].completed = [raw]() { raw->pending.fetchAndAddOrdered(-1); };
        if (i < kTargets) {
            readBackTextureCounted(updates, QRhiReadbackDescription(r.targets[i].texture.get()), &raw->results[i]);
        } else {
            QRhiReadbackDescription description(r.output.get());
            description.setLevel(i == int(BackdropLevel::Light) ? 0 : 1);
            readBackTextureCounted(updates, description, &raw->results[i]);
        }
    }
    // R-282 audit: whoever drops it, QRhi completes it
    keepReadbackUntilDone(set, [](const void *p) {
        return static_cast<const Readback *>(p)->done();
    });
    QMutexLocker lock(&m_mutex);
    m_readback = set;
}

bool BackdropPyramid::takeLevels(QList<BackdropLevelPixels> *out)
{
    QMutexLocker lock(&m_mutex);
    if (!m_readback || !m_readback->done())
        return false;
    out->clear();
    for (int i = 0; i < int(BackdropLevel::Count); ++i) {
        const QRhiReadbackResult &result = m_readback->results[i];
        BackdropLevelPixels level;
        level.name = backdropLevelName(BackdropLevel(i));
        level.size = result.pixelSize;
        level.rgba = result.data;
        out->append(level);
    }
    m_readback.reset();
    return true;
}

void BackdropPyramid::release()
{
    m_ready.storeRelease(0);
    m_builtFrom = 0;
    m_outputClear = false;
    m_window = QSize();
    if (!m_res)
        return;
    Resources &r = *m_res;
    r.clearPipeline.reset();
    for (auto &p : r.pipelines)
        p.reset();
    for (auto &b : r.bindings)
        b.reset();
    for (auto &b : r.blocks)
        b.reset();
    r.clearBindings.reset();
    r.sampler.reset();
    r.vertices.reset();
    for (int level = 1; level >= 0; --level) {
        r.outputTarget[level].reset();
        r.outputPass[level].reset();
    }
    r.output.reset();
    for (ColorTarget &t : r.targets)
        t.reset();
    m_res.reset();
    setLive(0);
    m_wanting.storeRelease(1); // made again later (woken): a build is wanted then
}

QJsonObject BackdropPyramid::stateJson() const
{
    QJsonObject o;
    o.insert(QStringLiteral("made"), m_live.loadRelaxed() > 0);
    o.insert(QStringLiteral("ready"), ready());
    o.insert(QStringLiteral("live_resources"), m_live.loadRelaxed());
    o.insert(QStringLiteral("wanting"), wanting());
    QMutexLocker lock(&m_mutex);
    o.insert(QStringLiteral("builds"), double(m_builds));
    o.insert(QStringLiteral("clears"), double(m_clears));
    o.insert(QStringLiteral("last_build_ms"), double(m_buildNs) / 1e6);
    o.insert(QStringLiteral("last_reason"), m_lastReason);
    o.insert(QStringLiteral("error"), m_error);
    o.insert(QStringLiteral("layer"), QJsonArray { m_lastLayer.width(), m_lastLayer.height() });
    o.insert(QStringLiteral("layer_origin"), QJsonArray { m_lastOrigin.x(), m_lastOrigin.y() });
    o.insert(QStringLiteral("rows_up"), m_rowsUp);
    o.insert(QStringLiteral("readback_pending"), bool(m_readback) && !m_readback->done());
    o.insert(QStringLiteral("readback_ready"), bool(m_readback) && m_readback->done());
    return o;
}

// ------------------------------------------------------------------------------------------------- the item

namespace {

// The output as Qt Quick sees it: a non-owning wrapper (the node owns the pyramid). Sampled linearly between its two
// levels (MaterialSurface's textureLod), clamped, as the Python texture is.
class PyramidTexture final : public QSGTexture
{
public:
    explicit PyramidTexture(std::shared_ptr<BackdropPyramid> pyramid) : m_pyramid(std::move(pyramid))
    {
        setFiltering(QSGTexture::Linear);
        setMipmapFiltering(QSGTexture::Linear);
        setHorizontalWrapMode(QSGTexture::ClampToEdge);
        setVerticalWrapMode(QSGTexture::ClampToEdge);
    }
    qint64 comparisonKey() const override { return qint64(quintptr(m_pyramid->output())); }
    QRhiTexture *rhiTexture() const override { return m_pyramid->output(); }
    QSize textureSize() const override { return m_pyramid->outputSize(); }
    bool hasAlphaChannel() const override { return true; }
    bool hasMipmaps() const override { return true; }

private:
    std::shared_ptr<BackdropPyramid> m_pyramid;
};

// The item's texture provider: the node's wrapper, handed out only once the output is ready (written by a clear or a
// build). Render thread (Qt Quick's ShaderEffect asks at its sync).
class BackdropProvider final : public QSGTextureProvider
{
public:
    explicit BackdropProvider(std::weak_ptr<BackdropItem::Shared> shared) : m_shared(std::move(shared)) {}
    QSGTexture *texture() const override;

private:
    std::weak_ptr<BackdropItem::Shared> m_shared;
};

} // namespace

// What the node's last sync found, in plain fields: their JSON is made only when a state is asked for.
struct NodeFacts
{
    bool taken = false;       // false until the first sync
    QSize window;             // the window's framebuffer
    bool registered = false;  // the frame driver records the pyramid
    int drivers = 0;
    QString error;

    QJsonObject toJson() const
    {
        if (!taken)
            return QJsonObject();
        QJsonObject o;
        o.insert(QStringLiteral("window_pixels"), QJsonArray { window.width(), window.height() });
        o.insert(QStringLiteral("registered"), registered);
        o.insert(QStringLiteral("drivers"), drivers);
        o.insert(QStringLiteral("error"), error);
        return o;
    }
};

// Shared by the item (GUI thread) and its node (render thread).
struct BackdropItem::Shared
{
    QMutex mutex;
    BackdropRequest request;                  // GUI writes, the node's sync reads
    QSGTexture *texture = nullptr;            // render thread: the node's wrapper, handed out once the output is ready
    std::weak_ptr<BackdropPyramid> pyramid;   // the node's (state)
    NodeFacts nodeFacts;                      // the node's last sync
    QSGTextureProvider *provider = nullptr;   // GUI-thread object; deleted (later) with the last owner of this

    ~Shared()
    {
        if (provider)
            provider->deleteLater();
    }
};

namespace {

QSGTexture *BackdropProvider::texture() const
{
    const std::shared_ptr<BackdropItem::Shared> shared = m_shared.lock();
    if (!shared)
        return nullptr;
    QMutexLocker lock(&shared->mutex);
    const std::shared_ptr<BackdropPyramid> pyramid = shared->pyramid.lock();
    if (!shared->texture || !pyramid || !pyramid->ready() || !pyramid->output())
        return nullptr;
    return shared->texture;
}

// The node's listener of the output's ready edge: the cards' ShaderEffects ask the provider again (its textureChanged,
// emitted on the render thread, queued to them).
class ProviderNotifier final : public BackdropPyramid::ReadyListener
{
public:
    explicit ProviderNotifier(std::shared_ptr<BackdropItem::Shared> shared) : m_shared(std::move(shared)) {}
    void outputReady() override
    {
        if (m_shared->provider)
            Q_EMIT m_shared->provider->textureChanged();
    }

private:
    std::shared_ptr<BackdropItem::Shared> m_shared;
};

} // namespace

class BackdropNode final : public QSGNode
{
public:
    BackdropNode(std::shared_ptr<BackdropItem::Shared> shared, std::shared_ptr<WindowSurfaces> registry)
        : m_shared(std::move(shared)), m_registry(std::move(registry)), m_pyramid(std::make_shared<BackdropPyramid>())
    {
        m_texture = new PyramidTexture(m_pyramid);
        m_pyramid->setReadyListener(std::make_shared<ProviderNotifier>(m_shared));
        QMutexLocker lock(&m_shared->mutex);
        m_shared->pyramid = m_pyramid;
    }

    ~BackdropNode() override
    {
        // Render thread: the item's removal (Qt's next sync) or the scene graph's invalidation (the QRhi alive).
        m_registry->removeBackdrop(m_pyramid.get());
        {
            QMutexLocker lock(&m_shared->mutex);
            m_shared->texture = nullptr;
            m_shared->pyramid.reset();
        }
        m_pyramid->setReadyListener(nullptr);
        m_pyramid->release();
        delete m_texture;
        if (m_shared->provider)
            Q_EMIT m_shared->provider->textureChanged();
    }

    const WindowSurfaces *registry() const { return m_registry.get(); }

    void sync(QRhi *rhi, const QSize &window, const BackdropRequest &request)
    {
        QString error;
        if (request.parked) {
            if (m_registered) {
                // Demand went to zero: the consumers were unbound on the GUI side before this sync, so nothing samples
                // the output any more; every QRhi object goes and the frame driver never sees the pyramid.
                m_registry->removeBackdrop(m_pyramid.get());
                m_registered = false;
                {
                    QMutexLocker lock(&m_shared->mutex);
                    m_shared->texture = nullptr;
                }
                if (m_shared->provider)
                    Q_EMIT m_shared->provider->textureChanged();
            }
            m_pyramid->sync(rhi, window, request, &error);
        } else {
            if (!m_registered) {
                m_registry->addBackdrop(m_pyramid);
                m_registered = true;
            }
            const bool ok = m_pyramid->sync(rhi, window, request, &error);
            {
                QMutexLocker lock(&m_shared->mutex);
                m_shared->texture = m_texture;
            }
            if (ok && m_pyramid->wanting())
                m_registry->noteBackdropWanting(); // the next frame edge records it, the layer unchanged
        }
        const int drivers = m_registry->drivers();
        QMutexLocker lock(&m_shared->mutex);
        m_shared->nodeFacts = NodeFacts { true, window, m_registered, drivers, error };
    }

private:
    std::shared_ptr<BackdropItem::Shared> m_shared;
    std::shared_ptr<WindowSurfaces> m_registry;
    std::shared_ptr<BackdropPyramid> m_pyramid;
    PyramidTexture *m_texture = nullptr;
    bool m_registered = false;
};

BackdropItem::BackdropItem(QQuickItem *parent) : QQuickItem(nullptr), m_shared(std::make_shared<Shared>())
{
    g_liveItems.fetchAndAddRelaxed(1);
    setFlag(QQuickItem::ItemHasContents, true);
    // The provider hands out the node's wrapper only once the output is ready (written by a clear or a build).
    m_shared->provider = new BackdropProvider(std::weak_ptr<Shared>(m_shared));
    setParent(parent);
    setParentItem(parent);
}

BackdropItem::~BackdropItem()
{
    g_liveItems.fetchAndAddRelaxed(-1);
}

int BackdropItem::liveItems()
{
    return g_liveItems.loadRelaxed();
}

QSGTextureProvider *BackdropItem::textureProvider() const
{
    return m_shared->provider;
}

void BackdropItem::setParked(bool parked)
{
    {
        QMutexLocker lock(&m_shared->mutex);
        if (m_shared->request.parked == parked)
            return;
        m_shared->request.parked = parked;
    }
    update();
}

bool BackdropItem::parked() const
{
    QMutexLocker lock(&m_shared->mutex);
    return m_shared->request.parked;
}

void BackdropItem::setDimming(double opacity)
{
    const double keep = 1.0 - qBound(0.0, opacity, 1.0);
    {
        QMutexLocker lock(&m_shared->mutex);
        if (m_shared->request.dimmingKeep == keep)
            return;
        m_shared->request.dimmingKeep = keep;
    }
    update();
}

void BackdropItem::requestBuild()
{
    {
        QMutexLocker lock(&m_shared->mutex);
        ++m_shared->request.builds;
    }
    update();
}

void BackdropItem::requestReadback()
{
    {
        QMutexLocker lock(&m_shared->mutex);
        ++m_shared->request.readbacks;
    }
    update();
}

bool BackdropItem::takeLevels(QList<BackdropLevelPixels> *out)
{
    std::shared_ptr<BackdropPyramid> pyramid;
    {
        QMutexLocker lock(&m_shared->mutex);
        pyramid = m_shared->pyramid.lock();
    }
    return pyramid && pyramid->takeLevels(out);
}

QJsonObject BackdropItem::stateJson() const
{
    std::shared_ptr<BackdropPyramid> pyramid;
    QJsonObject o;
    {
        QMutexLocker lock(&m_shared->mutex);
        pyramid = m_shared->pyramid.lock();
        o.insert(QStringLiteral("parked"), m_shared->request.parked);
        o.insert(QStringLiteral("dimming_keep"), m_shared->request.dimmingKeep);
        o.insert(QStringLiteral("texture_handed_out"), m_shared->texture != nullptr);
        o.insert(QStringLiteral("node"), m_shared->nodeFacts.toJson());
    }
    o.insert(QStringLiteral("in_window"), window() != nullptr);
    o.insert(QStringLiteral("pyramid"), pyramid ? QJsonValue(pyramid->stateJson()) : QJsonValue());
    return o;
}

void BackdropItem::itemChange(ItemChange change, const ItemChangeData &value)
{
    if (change == QQuickItem::ItemSceneChange)
        m_surfaces = value.window ? WindowSurfaces::forWindow(value.window) : nullptr;
    if (change == QQuickItem::ItemDevicePixelRatioHasChanged)
        update();
    QQuickItem::itemChange(change, value);
}

void BackdropItem::geometryChange(const QRectF &newGeometry, const QRectF &oldGeometry)
{
    // The owner sizes the item with the scene root, so a window resize reaches the node's sync (the pyramid's size is
    // the window framebuffer's, read there).
    QQuickItem::geometryChange(newGeometry, oldGeometry);
    if (newGeometry.size() != oldGeometry.size())
        update();
}

QSGNode *BackdropItem::updatePaintNode(QSGNode *oldNode, UpdatePaintNodeData *data)
{
    Q_UNUSED(data);
    // Render thread, the GUI thread blocked (Qt's sync).
    auto *node = static_cast<BackdropNode *>(oldNode);
    QQuickWindow *w = window();
    QRhi *rhi = w ? w->rhi() : nullptr;
    BackdropRequest request;
    {
        QMutexLocker lock(&m_shared->mutex);
        request = m_shared->request;
    }
    if (!rhi || !m_surfaces)
        return node;
    if (node && node->registry() != m_surfaces.get()) {
        delete node; // another window's scene graph: start over in this one
        node = nullptr;
    }
    if (!node) {
        if (request.parked)
            return nullptr; // never made while nobody wants it
        node = new BackdropNode(m_shared, m_surfaces);
    }
    node->sync(rhi, windowFramebufferPixels(w), request);
    return node;
}

BackdropCounts backdropCounts()
{
    BackdropCounts c;
    c.items = g_liveItems.loadRelaxed();
    c.pyramids = g_livePyramids.loadRelaxed();
    c.resources = g_liveResources.loadRelaxed();
    c.builds = g_builds.loadRelaxed();
    return c;
}

} // namespace srpss_core
