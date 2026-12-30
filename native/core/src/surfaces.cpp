#include "surfaces.h"
#include "backdrop.h"
#include "frame_work.h"
#include "gl_sampler_state.h"

#include "conventions.h"
#include "core_shader_files.h" // shaders/*.{vert,frag} with the conventions include, baked by qsb
#include "job_service.h"
#include "pipeline_door.h"
#include "rhi_owned.h"

#include <rhi/qrhi.h>
#include <rhi/qshader.h>

#include <QtCore/QHash>
#include <QtCore/QPointer>
#include <QtGui/QColor>
#include <QtQuick/QQuickWindow>

namespace srpss_core {

namespace {

// std140, the pattern pass's block (shaders/pattern.frag).
struct PatternBlock
{
    float targetSize[4]; // xy: the target in pixels
    float pattern[4];    // x: SurfacePattern
};
static_assert(sizeof(PatternBlock) == 32, "std140 Pattern block");

// A triangle over the whole viewport in clip space (no matrix: the content depends only on the texel it lands on).
constexpr float kFullTriangle[6] = { -1.0f, -1.0f, 3.0f, -1.0f, -1.0f, 3.0f };
constexpr int kTargetObjects = 3; // texture, render target, pass descriptor
constexpr int kPassObjects = 5;   // three buffers, bindings, pipeline

QAtomicInteger<int> g_liveSurfaces { 0 };
QAtomicInteger<int> g_liveResources { 0 };
QAtomicInteger<int> g_retiring { 0 };          // N3.8: retire entries in every window
QAtomicInteger<qint64> g_leftToServices { 0 }; // entries a registry left to their services when it went
QAtomicInteger<qint64> g_invalidationReleased { 0 }; // 13.1: entries released at their window's invalidation
QAtomicInteger<qint64> g_windowsInvalidated { 0 };  // 13.1: registries whose window's scene graph went
QAtomicInteger<qint64> g_retiredAfterInvalidation { 0 }; // 13.1: retired after it, left to their services at once
QAtomicInteger<quint64> g_drawnGenerations { 0 }; // N5.7b: a surface's drawn frames, process-unique

quint64 nextDrawnGeneration()
{
    return g_drawnGenerations.fetchAndAddRelaxed(1) + 1;
}

struct RegistryEntry
{
    QPointer<QQuickWindow> window;
    std::weak_ptr<WindowSurfaces> surfaces;
};

QMutex &registryMutex()
{
    static QMutex &mutex = *new QMutex;
    return mutex;
}

QHash<QQuickWindow *, RegistryEntry> &registry()
{
    static auto &entries = *new QHash<QQuickWindow *, RegistryEntry>;
    return entries;
}

} // namespace

bool parseSurfacePattern(const QString &text, SurfacePattern *out)
{
    if (text == QLatin1String("texel_id")) {
        *out = SurfacePattern::TexelIdentity;
        return true;
    }
    if (text == QLatin1String("white")) {
        *out = SurfacePattern::White;
        return true;
    }
    return false;
}

QString surfacePatternName(SurfacePattern pattern)
{
    return pattern == SurfacePattern::White ? QStringLiteral("white") : QStringLiteral("texel_id");
}

bool parseSurfaceLayer(const QString &text, SurfaceLayer *out)
{
    if (text == QLatin1String("content")) {
        *out = SurfaceLayer::Content;
        return true;
    }
    if (text == QLatin1String("background")) {
        *out = SurfaceLayer::Background;
        return true;
    }
    return false;
}

QString surfaceLayerName(SurfaceLayer layer)
{
    return layer == SurfaceLayer::Background ? QStringLiteral("background") : QStringLiteral("content");
}

// ------------------------------------------------------------------------------------------------- Surface

struct Surface::Resources
{
    QRhi *rhi = nullptr;
    ColorTarget target;
    RhiOwned<QRhiTexture> frozen;
    bool copyPending = false;
    RhiOwned<QRhiBuffer> vertices;
    RhiOwned<QRhiBuffer> uniforms;
    RhiOwned<QRhiBuffer> conventions;
    RhiOwned<QRhiShaderResourceBindings> srb;
    RhiOwned<QRhiGraphicsPipeline> pipeline;
    bool staticUploaded = false;
};

Surface::Surface()
{
    g_liveSurfaces.fetchAndAddRelaxed(1);
}

Surface::~Surface()
{
    release();
    g_liveSurfaces.fetchAndAddRelaxed(-1);
}

int Surface::liveSurfaces()
{
    return g_liveSurfaces.loadRelaxed();
}

int Surface::liveResourcesTotal()
{
    return g_liveResources.loadRelaxed();
}

void Surface::setLive(int count)
{
    const int before = m_live.fetchAndStoreRelaxed(count);
    g_liveResources.fetchAndAddRelaxed(count - before);
}

QRhiTexture *Surface::texture() const
{
    return m_res ? m_res->target.texture.get() : nullptr;
}

QSize Surface::pixelSize() const
{
    return (m_res && m_res->target.texture) ? m_res->target.texture->pixelSize() : QSize();
}

QString Surface::lastPrime() const
{
    QMutexLocker lock(&m_mutex);
    return m_lastPrime;
}

QRhiTexture *Surface::resumeTexture() const
{
    return m_res ? m_res->frozen.get() : nullptr;
}

bool Surface::beginResume()
{
    if (resumeTexture())
        return true;
    if (!m_res || !drawnGeneration() || m_res->rhi->backend() != QRhi::Vulkan)
        return false;
    auto &r = *m_res;
    r.frozen.reset(r.rhi->newTexture(texture()->format(), pixelSize(), 1));
    if (!r.frozen->create()) {
        r.frozen.reset();
        return false;
    }
    setLive(liveResources() + 1);
    r.copyPending = true;
    markDirty();
    return true;
}

void Surface::endResume()
{
    if (resumeTexture()) {
        m_res->frozen.reset();
        m_res->copyPending = false;
        setLive(liveResources() - 1);
    }
}

void Surface::addWork(const FrameWork &done)
{
    m_work.add(done);
    const QByteArray label = m_content ? m_content->label() : QByteArray();
    if (label == m_workLabel) // only this thread writes it
        return;
    QMutexLocker lock(&m_mutex);
    m_workLabel = label;
}

QByteArray Surface::workLabel() const
{
    QMutexLocker lock(&m_mutex);
    return m_workLabel;
}

void Surface::setPattern(SurfacePattern pattern)
{
    if (pattern == m_pattern)
        return;
    m_pattern = pattern;
    m_dirty.storeRelease(1);
}

void Surface::setContent(const std::shared_ptr<SurfaceContent> &content)
{
    if (content == m_content)
        return;
    if (m_content)
        m_content->release();
    m_content = content;
    m_dirty.storeRelease(1);
}

bool Surface::ensureTarget(QRhi *rhi, const QSize &pixels, QString *error, QRhiTexture::Format format)
{
    if (!rhi || pixels.width() < 1 || pixels.height() < 1) {
        *error = QStringLiteral("a surface needs a QRhi and a size of at least one pixel");
        return false;
    }
    if (m_res && m_res->rhi != rhi) {
        // The node (and with it this surface) goes with Qt's scene graph, so a second QRhi means a broken lifetime.
        *error = QStringLiteral("the surface was created on another QRhi");
        return false;
    }
    if (m_res && m_res->target.texture && m_res->target.texture->format() != format)
        release(); // another texel format: every object again (the content's pipelines follow its new pass)
    if (!m_res) {
        auto res = std::make_unique<Resources>();
        res->rhi = rhi;
        if (!createColorTarget(rhi, pixels, QByteArrayLiteral("srpss core surface"), &res->target, error, false,
                               format))
            return false;
        m_res = std::move(res);
        setLive(kTargetObjects);
        m_targetClear = false;                 // a new target's texels are not known to be anything
        m_drawnGeneration = 0;
        m_dirty.storeRelease(1);
        return true;
    }
    if (m_res->target.texture->pixelSize() == pixels)
        return true;
    m_targetClear = false;
    m_drawnGeneration = 0;
    endResume();
    // The same objects at the new size (the render pass descriptor and the pipeline stay compatible: same format).
    m_res->target.texture->setPixelSize(pixels);
    if (!m_res->target.texture->create() || !m_res->target.renderTarget->create()) {
        *error = QStringLiteral("the surface target could not be resized to %1 x %2").arg(pixels.width()).arg(
            pixels.height());
        release();
        return false;
    }
    m_res->target.generation = nextTargetGeneration(); // another target for a content's latch (L4)
    m_dirty.storeRelease(1);
    return true;
}

bool Surface::ensurePass(QString *error)
{
    Resources &r = *m_res;
    if (r.pipeline)
        return true;
    QRhi *rhi = r.rhi;
    const QShader vs = shaderFrom(pattern_vert_qsb, pattern_vert_qsb_size);
    const QShader fs = shaderFrom(pattern_frag_qsb, pattern_frag_qsb_size);
    if (!vs.isValid() || !fs.isValid()) {
        *error = QStringLiteral("the pattern pass's baked shaders are not valid");
        return false;
    }
    r.vertices.reset(rhi->newBuffer(QRhiBuffer::Immutable, QRhiBuffer::VertexBuffer, sizeof(kFullTriangle)));
    r.uniforms.reset(rhi->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, sizeof(PatternBlock)));
    r.conventions.reset(rhi->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, sizeof(ConventionsBlock)));
    r.vertices->setName(QByteArrayLiteral("srpss core surface pattern vertices"));
    r.uniforms->setName(QByteArrayLiteral("srpss core surface pattern block"));
    r.conventions->setName(QByteArrayLiteral("srpss core surface conventions block"));
    if (!r.vertices->create() || !r.uniforms->create() || !r.conventions->create()) {
        *error = QStringLiteral("the pattern pass's buffers could not be created");
        return false;
    }
    r.srb.reset(rhi->newShaderResourceBindings());
    r.srb->setName(QByteArrayLiteral("srpss core surface pattern bindings"));
    r.srb->setBindings({
        QRhiShaderResourceBinding::uniformBuffer(0, QRhiShaderResourceBinding::FragmentStage, r.uniforms.get()),
        QRhiShaderResourceBinding::uniformBuffer(kConventionsBinding, QRhiShaderResourceBinding::FragmentStage,
                                                 r.conventions.get()) });
    if (!r.srb->create()) {
        *error = QStringLiteral("the pattern pass's bindings could not be created");
        return false;
    }
    r.pipeline.reset(doorGraphicsPipeline(rhi));
    r.pipeline->setName(QByteArrayLiteral("srpss core surface pattern"));
    r.pipeline->setTargetBlends({ QRhiGraphicsPipeline::TargetBlend() }); // blending off: every texel is written
    r.pipeline->setShaderStages({ { QRhiShaderStage::Vertex, vs }, { QRhiShaderStage::Fragment, fs } });
    QRhiVertexInputLayout layout;
    layout.setBindings({ { quint32(2 * sizeof(float)) } });
    layout.setAttributes({ { 0, 0, QRhiVertexInputAttribute::Float2, 0 } });
    r.pipeline->setVertexInputLayout(layout);
    r.pipeline->setCullMode(QRhiGraphicsPipeline::None);
    r.pipeline->setShaderResourceBindings(r.srb.get());
    r.pipeline->setRenderPassDescriptor(r.target.renderPass.get());
    if (!createPipeline(r.pipeline.get())) {
        *error = QStringLiteral("the pattern pass's pipeline could not be created");
        r.pipeline.reset();
        return false;
    }
    setLive(kTargetObjects + kPassObjects + (resumeTexture() ? 1 : 0));
    return true;
}

bool Surface::record(QRhi *rhi, QRhiCommandBuffer *cb, bool *recorded, QString *error)
{
    *recorded = false;
    if (!dirty())
        return true; // at rest: the target keeps what it holds
    if (!m_res || !m_res->target.isValid()) {
        *error = QStringLiteral("the surface has no target");
        return false;
    }
    if (m_res->rhi != rhi || !cb) {
        *error = QStringLiteral("the surface is recorded on another QRhi, or with no command buffer");
        return false;
    }
    if (m_res->copyPending) {
        auto *updates = rhi->nextResourceUpdateBatch();
        copyTextureCounted(updates, resumeTexture(), texture(), QRhiTextureCopyDescription());
        resourceUpdateCounted(cb, updates);
        m_res->copyPending = false;
    }
    if (m_content) {
        if (m_content->keepsTarget(rhi, m_res->target)) {
            // The target keeps what it holds (a refused frame, a latched failure). A target holding nothing of the
            // content's own (a first build that failed: never written, undefined on Vulkan; audit N29 round 2, M4) is
            // cleared to transparent once by the surface's own pass, never shown as it is.
            m_dirty.storeRelease(0);
            if (!m_targetClear && !m_content->holdsFrame(m_res->target))
                return clearTarget(rhi, cb, recorded, error);
            return true;
        }
        // A mode's content (N2.5): its own passes into the same target, primed for the load first (rule C).
        const QString prime = primeForLoad(rhi, cb, m_res->target.texture.get());
        if (!m_content->record(rhi, cb, m_res->target, error)) {
            // Not retried every frame (audit 14 Nov, M2): the surface records again only when its content's inputs
            // change (a new frame, card, program or settings marks it dirty), and the content fails fast meanwhile.
            // A target with no frame of the content's in it is cleared once (M4); a frame of its own stays for the
            // route to fade the card out over (fade, never vanish).
            m_dirty.storeRelease(0);
            if (!m_targetClear && !m_content->holdsFrame(m_res->target)) {
                QString ignored;
                clearTarget(rhi, cb, recorded, &ignored);
            }
            if (!m_content->holdsFrame(m_res->target))
                m_drawnGeneration = 0;
            return false;
        }
        m_dirty.storeRelease(0);
        if (m_content->keptTargetLastRecord()) {
            // No pass: the target keeps the frame it holds (N5.7a, a still whose drawn inputs did not change).
            m_kept.fetchAndAddRelaxed(1);
            return true;
        }
        m_targetClear = !m_content->holdsFrame(m_res->target); // what the content did not draw it cleared by a draw
        m_drawnGeneration = m_targetClear ? 0 : nextDrawnGeneration(); // N5.7b: a new frame for the backdrop
        m_passes.fetchAndAddRelaxed(1);
        *recorded = true;
        QMutexLocker lock(&m_mutex);
        m_lastPrime = prime;
        return true;
    }
    return recordPattern(rhi, cb, m_pattern, recorded, error);
}

bool Surface::clearTarget(QRhi *rhi, QRhiCommandBuffer *cb, bool *recorded, QString *error)
{
    if (!recordPattern(rhi, cb, SurfacePattern::Transparent, recorded, error))
        return false;
    m_clears.fetchAndAddRelaxed(1);
    return true;
}

bool Surface::recordPattern(QRhi *rhi, QRhiCommandBuffer *cb, SurfacePattern pattern, bool *recorded, QString *error)
{
    if (!ensurePass(error))
        return false;
    Resources &r = *m_res;
    QRhiTexture *texture = r.target.texture.get();
    const QString prime = primeForLoad(rhi, cb, texture); // rule C: Qt Quick sampled it since our last pass
    QRhiResourceUpdateBatch *updates = rhi->nextResourceUpdateBatch();
    if (!r.staticUploaded) {
        uploadStaticBufferCounted(updates, r.vertices.get(), kFullTriangle);
        const ConventionsBlock block = targetConventions(rhi); // F1, F2: the block of a target the core owns
        updateDynamicBufferCounted(updates, r.conventions.get(), 0, sizeof(ConventionsBlock), &block);
        r.staticUploaded = true;
    }
    const QSize size = texture->pixelSize();
    PatternBlock block = {};
    block.targetSize[0] = float(size.width());
    block.targetSize[1] = float(size.height());
    block.pattern[0] = float(int(pattern));
    updateDynamicBufferCounted(updates, r.uniforms.get(), 0, sizeof(PatternBlock), &block);
    // The target keeps its contents (rule B): the triangle covers every texel with blending off, so nothing earlier
    // survives the pass.
    beginPassCounted(cb, r.target.renderTarget.get(), QColor(0, 0, 0, 0), { 1.0f, 0 }, updates);
    setGraphicsPipelineAdopting(cb, r.pipeline.get());
    cb->setViewport(QRhiViewport(0, 0, float(size.width()), float(size.height())));
    cb->setShaderResources();
    const QRhiCommandBuffer::VertexInput input(r.vertices.get(), 0);
    cb->setVertexInput(0, 1, &input);
    drawCounted(cb, 3);
    endPassCounted(cb);
    m_dirty.storeRelease(0);
    m_targetClear = pattern == SurfacePattern::Transparent;
    m_drawnGeneration = m_targetClear ? 0 : nextDrawnGeneration();
    m_passes.fetchAndAddRelaxed(1);
    *recorded = true;
    QMutexLocker lock(&m_mutex);
    m_lastPrime = prime;
    return true;
}

void Surface::release()
{
    if (m_content)
        m_content->release(); // the content stays set: a later target records it again
    if (!m_res)
        return;
    m_res->pipeline.reset();
    m_res->srb.reset();
    m_res->conventions.reset();
    m_res->uniforms.reset();
    m_res->vertices.reset();
    m_res->target.reset();
    m_res.reset();
    setLive(0);
    m_targetClear = false;
    m_drawnGeneration = 0;
    m_dirty.storeRelease(1);
}

// ------------------------------------------------------------------------------------------------- WindowSurfaces

std::shared_ptr<WindowSurfaces> WindowSurfaces::existing(QQuickWindow *window)
{
    QMutexLocker lock(&registryMutex());
    const auto it = registry().constFind(window);
    if (it == registry().constEnd() || it->window.isNull())
        return nullptr;
    return it->surfaces.lock();
}

std::shared_ptr<WindowSurfaces> WindowSurfaces::forWindow(QQuickWindow *window)
{
    // A destroyed window's registry an item still held at this address: let go after the lock, which its end takes.
    std::shared_ptr<WindowSurfaces> former;
    QMutexLocker lock(&registryMutex());
    RegistryEntry &entry = registry()[window];
    std::shared_ptr<WindowSurfaces> surfaces = entry.surfaces.lock();
    if (entry.window.isNull())
        former.swap(surfaces);
    if (!surfaces) {
        surfaces = std::make_shared<WindowSurfaces>();
        surfaces->m_window = window;
        entry.window = window;
        entry.surfaces = surfaces;
        // Audit N38 M1: the window's frame count opens again after every rendered frame, once per registry (a direct
        // connection on the render thread; the window as context removes it with the window, the registry with itself:
        // plan 13.1's audit found them piling up on a long-lived window that made a registry again).
        const std::weak_ptr<WindowSurfaces> weak = surfaces;
        QList<QMetaObject::Connection> &edges = surfaces->m_windowEdges;
        edges.append(QObject::connect(window, &QQuickWindow::afterRendering, window, [weak]() {
            if (const std::shared_ptr<WindowSurfaces> live = weak.lock())
                live->frameRendered();
        }, Qt::DirectConnection));
        // Plan 13.1 (R-282): the window's last edge releases its retire list, driver or not (render thread).
        // window->rhi() is alive here on every path: Qt's render loop emits this from its render context's
        // invalidation and only after that destroys the QRhi and clears the window's (QQuickWindow::rhi() reads
        // QQuickWindowPrivate::rhi; R-282 has the reading of Qt's source and of Qt6Quick.dll).
        edges.append(QObject::connect(window, &QQuickWindow::sceneGraphInvalidated, window, [weak, window]() {
            if (const std::shared_ptr<WindowSurfaces> live = weak.lock())
                live->releaseAtInvalidation(window->rhi());
        }, Qt::DirectConnection));
    }
    return surfaces;
}

void WindowSurfaces::driverAttached()
{
    QMutexLocker lock(&m_mutex);
    ++m_drivers;
}

void WindowSurfaces::driverDetached()
{
    QMutexLocker lock(&m_mutex);
    if (m_drivers > 0)
        --m_drivers;
}

int WindowSurfaces::drivers() const
{
    QMutexLocker lock(&m_mutex);
    return m_drivers;
}

void WindowSurfaces::add(const std::shared_ptr<Surface> &surface)
{
    QMutexLocker lock(&m_mutex);
    for (const std::shared_ptr<Surface> &s : m_surfaces) {
        if (s == surface)
            return;
    }
    m_surfaces.append(surface);
}

void WindowSurfaces::remove(const Surface *surface)
{
    QMutexLocker lock(&m_mutex);
    for (qsizetype i = 0; i < m_surfaces.size(); ++i) {
        if (m_surfaces.at(i).get() == surface) {
            m_surfaces.removeAt(i);
            return;
        }
    }
}

int WindowSurfaces::count() const
{
    QMutexLocker lock(&m_mutex);
    return int(m_surfaces.size());
}

WindowWork WindowSurfaces::work() const
{
    WindowWork out;
    out.whole = m_work.read();
    // Under the lock, so that no reader is ever the last to hold a surface: those go on the render thread.
    QMutexLocker lock(&m_mutex);
    out.shares.reserve(m_surfaces.size() + m_backdrops.size());
    for (const std::shared_ptr<Surface> &s : m_surfaces)
        out.shares.append(WindowWork::Share { surfaceLayerName(s->layer()).toLatin1(), s->workLabel(), s->work() });
    for (const std::shared_ptr<BackdropPyramid> &p : m_backdrops)
        out.shares.append(WindowWork::Share { QByteArrayLiteral("backdrop"), QByteArray(), p->work() });
    return out;
}

QList<std::shared_ptr<Surface>> WindowSurfaces::dirtySurfaces() const
{
    QList<std::shared_ptr<Surface>> dirty;
    QMutexLocker lock(&m_mutex);
    // D5.2's dependency order (N5.7a): the background layer first, then every other surface as it was added.
    for (const std::shared_ptr<Surface> &s : m_surfaces) {
        if (s->layer() == SurfaceLayer::Background && s->dirty())
            dirty.append(s);
    }
    for (const std::shared_ptr<Surface> &s : m_surfaces) {
        if (s->layer() != SurfaceLayer::Background && s->dirty())
            dirty.append(s);
    }
    return dirty;
}

// ------------------------------------------------------------------------------------------------- backdrops (N5.7b)

void WindowSurfaces::addBackdrop(const std::shared_ptr<BackdropPyramid> &pyramid)
{
    if (!pyramid)
        return;
    QMutexLocker lock(&m_mutex);
    for (const std::shared_ptr<BackdropPyramid> &p : m_backdrops) {
        if (p == pyramid)
            return;
    }
    m_backdrops.append(pyramid);
}

void WindowSurfaces::removeBackdrop(const BackdropPyramid *pyramid)
{
    QMutexLocker lock(&m_mutex);
    for (qsizetype i = 0; i < m_backdrops.size(); ++i) {
        if (m_backdrops.at(i).get() == pyramid) {
            m_backdrops.removeAt(i);
            return;
        }
    }
}

QList<std::shared_ptr<BackdropPyramid>> WindowSurfaces::backdrops() const
{
    QMutexLocker lock(&m_mutex);
    return m_backdrops;
}

std::shared_ptr<Surface> WindowSurfaces::backgroundSource() const
{
    // Render thread (drawnGeneration is the render thread's). The newest layer holding a frame; else the newest layer.
    QMutexLocker lock(&m_mutex);
    std::shared_ptr<Surface> newest;
    for (qsizetype i = m_surfaces.size() - 1; i >= 0; --i) {
        const std::shared_ptr<Surface> &s = m_surfaces.at(i);
        if (s->layer() != SurfaceLayer::Background)
            continue;
        if (s->drawnGeneration() != 0)
            return s;
        if (!newest)
            newest = s;
    }
    return newest;
}

// ------------------------------------------------------------------------------------------------- the retire list (N3.8)

int WindowSurfaces::registered()
{
    QMutexLocker lock(&registryMutex());
    return int(registry().size());
}

WindowSurfaces::~WindowSurfaces()
{
    {
        // Its entry leaves with it, unless a registry made since holds the window's address (forWindow).
        QMutexLocker lock(&registryMutex());
        const auto entry = registry().constFind(m_window);
        if (entry != registry().constEnd() && entry->surfaces.expired())
            registry().erase(entry);
    }
    // No driver released these (none attached, or the nodes went after the driver's release): their services destroy
    // them when they stop, after Qt's QRhi is gone (D9 as built point 6). Nothing here may release them earlier.
    for (const QMetaObject::Connection &edge : std::as_const(m_windowEdges))
        QObject::disconnect(edge);            // thread-safe; a connection the window already removed is a no-op
    const int left = int(m_retired.size());
    m_retired.clear();
    if (left) {
        g_retiring.fetchAndAddRelaxed(-left);
        g_leftToServices.fetchAndAddRelaxed(left);
    }
}

void WindowSurfaces::retire(const std::shared_ptr<JobService> &service, quint64 output)
{
    if (!service || !output)
        return;
    if (m_invalidated.loadAcquire()) {
        // Plan 13.1 (R-282): retired after this window's scene graph went (Qt deleted its content after signalling,
        // or a node outlived the invalidation): no frame of this window follows to release it, so it is left to its
        // service now, as ~WindowSurfaces leaves what it holds (D9 as built point 6), never counted as in flight.
        g_leftToServices.fetchAndAddRelaxed(1);
        g_retiredAfterInvalidation.fetchAndAddRelaxed(1);
        return;
    }
    {
        QMutexLocker lock(&m_mutex);
        Retired r;
        r.service = service;
        r.output = output;
        r.lastUse = m_edges.loadAcquire();
        m_retired.append(r);
        m_retiring.fetchAndAddOrdered(1);
        g_retiring.fetchAndAddRelaxed(1);
    }
    requestFrame(); // M2: the frames the release waits for are rendered even if nothing else changes
}

void WindowSurfaces::requestFrame()
{
    QQuickWindow *window = m_window;
    if (!window)
        return;
    m_frameRequests.fetchAndAddRelaxed(1);
    // Queued to the window's own thread with the window as context: dropped if the window is destroyed first.
    QMetaObject::invokeMethod(window, [window]() { window->update(); }, Qt::QueuedConnection);
}

int WindowSurfaces::releaseRetired(qint64 edge, int framesInFlight)
{
    QList<Retired> due;
    {
        QMutexLocker lock(&m_mutex);
        for (qsizetype i = m_retired.size() - 1; i >= 0; --i) {
            if (m_retired.at(i).lastUse + qMax(1, framesInFlight) <= edge)
                due.append(m_retired.takeAt(i));
        }
        m_retiring.fetchAndAddOrdered(-int(due.size()));
    }
    g_retiring.fetchAndAddRelaxed(-int(due.size()));
    for (const Retired &r : due)
        r.service->release(r.output); // queued to the job thread (never waits)
    if (retiring())
        requestFrame();               // M2: the next frame, for the entries still waiting (an edge per frame)
    return int(due.size());
}

int WindowSurfaces::releaseAllRetired()
{
    QList<Retired> all;
    {
        QMutexLocker lock(&m_mutex);
        all.swap(m_retired);
        m_retiring.fetchAndAddOrdered(-int(all.size()));
    }
    g_retiring.fetchAndAddRelaxed(-int(all.size()));
    for (const Retired &r : all)
        r.service->release(r.output);
    return int(all.size());
}

int WindowSurfaces::releaseAtInvalidation(QRhi *rhi)
{
    // Plan 13.1 (R-282): Qt deleted the window's nodes before this signal, and their releaseFront retired the job
    // outputs they showed into this list. No frame of this window follows, so releaseRetired's frame edge never comes;
    // a driver still attached does this same release in its own handler (FrameDriver::onSceneGraphInvalidated), but a
    // driver detached first (the Studio's retirement detaches its viewport before the window goes) is no longer
    // connected. Outside any frame, after QRhi::finish (the frames that sampled them completed), as the driver does.
    // From here until the window renders again, what is retired goes to its service at once (retire): no frame of
    // this window will release it, whatever order Qt deletes the window's nodes and content in.
    m_invalidated.storeRelease(1);
    g_windowsInvalidated.fetchAndAddRelaxed(1);
    if (!retiring() || !rhi || rhi->isRecordingFrame())
        return 0;
    if (!rhi->isDeviceLost())
        rhi->finish();                        // a lost device's queue has nothing left to wait for
    const int released = releaseAllRetired();
    g_invalidationReleased.fetchAndAddRelaxed(released);
    return released;
}

qint64 WindowSurfaces::invalidationReleasedTotal()
{
    return g_invalidationReleased.loadRelaxed();
}

qint64 WindowSurfaces::windowsInvalidatedTotal()
{
    return g_windowsInvalidated.loadRelaxed();
}

qint64 WindowSurfaces::retiredAfterInvalidationTotal()
{
    return g_retiredAfterInvalidation.loadRelaxed();
}

int WindowSurfaces::retiringTotal()
{
    return g_retiring.loadRelaxed();
}

qint64 WindowSurfaces::leftToServicesTotal()
{
    return g_leftToServices.loadRelaxed();
}

} // namespace srpss_core
