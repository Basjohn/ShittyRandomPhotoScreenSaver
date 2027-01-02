#include "composite.h"

#include "core_shader_files.h" // shaders/*.{vert,frag}, baked by qsb
#include "item_notifier.h"
#include "mode_content.h"
#include "spectrum.h"
#include "surfaces.h"

#include <rhi/qrhi.h>
#include <rhi/qshader.h>

#include <QtCore/QAtomicInteger>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QMutex>
#include <QtCore/QPointF>
#include <QtCore/QPropertyAnimation>
#include <QtCore/QRect>
#include <QtCore/QSize>
#include <QtGui/QMatrix4x4>
#include <QtGui/QVector4D>
#include <QtQuick/QQuickWindow>
#include <QtQuick/QSGRendererInterface>
#include <QtQuick/QSGGeometry>
#include <QtQuick/QSGMaterial>
#include <QtQuick/QSGNode>
#include <QtQuick/QSGTexture>

#include <cmath>
#include <cstring>

namespace srpss_core {

// What the item's last sync found, in plain fields: every sync writes them while the GUI thread is blocked, so their JSON
// is made only when a state is asked for.
struct SyncFacts
{
    bool taken = false;          // false until the first sync
    double dpr = 1.0;
    QSizeF logical;              // the item's size
    QSize device;                // the same in whole device pixels
    bool deviceExact = false;    // it lies on whole device pixels, as its owner placed it (rendering/native/composite.py)
    QSize windowPixels;          // the window's framebuffer; invalid while the window has none
    bool node = false;
    bool placed = false;         // the node has its target, and what follows was set with it
    QSize texture;
    bool coverage = false;
    float coverageRect[4] = {};  // device pixels
    float coverageRadius = 0.0f;
    bool drawable = false;
    bool blending = false;
    SurfaceLayer layer = SurfaceLayer::Content;

    QJsonObject toJson() const;
};

// What the item's node reports back (render thread writes, GUI thread reads).
struct CompositeStats
{
    QAtomicInteger<qint64> syncs { 0 };
    QAtomicInteger<qint64> draws { 0 };          // the material's uniform updates: one per frame the node is drawn
    QAtomicInteger<qint64> dprMismatches { 0 };  // draws whose render-time device pixel ratio differed from the sync's
    QAtomicInteger<qint64> renderDprMicro { 0 }; // the last draw's device pixel ratio, in millionths
    // The last draw's shift of the item's origin onto whole target pixels (composite.vert, R-NEW), in millionths of a
    // pixel per axis: about 0 for an item placed on whole pixels, up to half a pixel for one placed between them.
    QAtomicInteger<qint64> originShiftMicroX { 0 };
    QAtomicInteger<qint64> originShiftMicroY { 0 };
    QAtomicInteger<int> nodes { 0 };
    mutable QMutex mutex; // guards the six below
    SyncFacts sync;       // the last sync's
    QSize windowPixels;   // the window's framebuffer as last seen by a sync (audit N29 L1)
    QSize windowLogical;  // the window's logical size at that sync (round 2, M3: a later resize makes it stale)
    double windowDpr = 0.0; // the window's effective device pixel ratio at that sync
    QString error;
    std::weak_ptr<Surface> surface; // the node's, while it lives
};

namespace {

QAtomicInteger<int> g_liveItems { 0 };

// A framebuffer that is the window's logical size times its device pixel ratio to within this many device pixels per
// axis is the window's as it is (Qt rounds the product: 1707 x 1.5 is 2560; a platform's extent may differ by one).
constexpr double kFramebufferSlack = 1.5;

// The window's framebuffer in device pixels: what Qt's scene graph renders into and projects the window's logical rect
// onto (audit N29 L1): a shown window's swapchain (its current pixel size), or a redirected window's render target (the
// hidden host's). Invalid when the window has neither yet.
QSize framebufferPixels(QQuickWindow *window)
{
    if (!window || !window->rendererInterface())
        return QSize();
    QSGRendererInterface *ri = window->rendererInterface();
    if (auto *swapchain = static_cast<QRhiSwapChain *>(
            ri->getResource(window, QSGRendererInterface::RhiSwapchainResource))) {
        const QSize size = swapchain->currentPixelSize();
        if (size.isValid() && !size.isEmpty())
            return size;
    }
    if (auto *target = static_cast<QRhiRenderTarget *>(
            ri->getResource(window, QSGRendererInterface::RhiRedirectRenderTarget))) {
        const QSize size = target->pixelSize();
        if (size.isValid() && !size.isEmpty())
            return size;
    }
    return QSize();
}

// The material block's members, at the offsets the baked shader reflects (N0.3 rule 5: never hand-computed).
struct CompositeOffsets
{
    int matrix = -1;
    int opacity = -1;
    int coverageOn = -1;
    int coverageRadius = -1;
    int quarters = -1;
    int coverageRect = -1;
    int sizes = -1;
    int viewport = -1;
    int resumeMix = -1;
    int clearDiscard = -1;
    int size = 0;
    bool valid() const
    {
        return matrix >= 0 && opacity >= 0 && coverageOn >= 0 && coverageRadius >= 0 && quarters >= 0
            && coverageRect >= 0 && sizes >= 0 && viewport >= 0 && resumeMix >= 0 && clearDiscard >= 0 && size > 0;
    }
};

// Both stages declare the one block; a member one stage leaves unread may be missing from its reflection, so each
// stage's members fill what the other's did not.
void reflectOffsets(const QShader &shader, CompositeOffsets *out)
{
    CompositeOffsets &o = *out;
    const QList<QShaderDescription::UniformBlock> blocks = shader.description().uniformBlocks();
    for (const QShaderDescription::UniformBlock &block : blocks) {
        if (block.binding != 0)
            continue;
        o.size = qMax(o.size, block.size);
        for (const QShaderDescription::BlockVariable &member : block.members) {
            if (member.name == QByteArrayLiteral("qt_Matrix"))
                o.matrix = member.offset;
            else if (member.name == QByteArrayLiteral("qt_Opacity"))
                o.opacity = member.offset;
            else if (member.name == QByteArrayLiteral("coverageOn"))
                o.coverageOn = member.offset;
            else if (member.name == QByteArrayLiteral("coverageRadius"))
                o.coverageRadius = member.offset;
            else if (member.name == QByteArrayLiteral("quarters"))
                o.quarters = member.offset;
            else if (member.name == QByteArrayLiteral("coverageRect"))
                o.coverageRect = member.offset;
            else if (member.name == QByteArrayLiteral("sizes"))
                o.sizes = member.offset;
            else if (member.name == QByteArrayLiteral("viewport"))
                o.viewport = member.offset;
            else if (member.name == QByteArrayLiteral("resumeMix"))
                o.resumeMix = member.offset;
            else if (member.name == QByteArrayLiteral("clearDiscard"))
                o.clearDiscard = member.offset;
        }
    }
}

// The shift composite.vert gives the item's origin, in the render target's pixels (R-NEW): onto the nearest pixel
// corner, the same float arithmetic as the stage. Reported in the item's state (origin_shift): an item placed on whole
// pixels shifts by float rounding only.
QPointF originShift(const QMatrix4x4 &matrix, const QRect &viewport)
{
    const QVector4D origin = matrix.map(QVector4D(0.0f, 0.0f, 0.0f, 1.0f));
    if (viewport.width() <= 0 || viewport.height() <= 0 || !(origin.w() > 0.0f))
        return QPointF();
    const float cornerX = (origin.x() / origin.w() * 0.5f + 0.5f) * float(viewport.width());
    const float cornerY = (origin.y() / origin.w() * 0.5f + 0.5f) * float(viewport.height());
    return QPointF(std::floor(cornerX + 0.5f) - cornerX, std::floor(cornerY + 0.5f) - cornerY);
}

void put(QByteArray *buffer, int offset, const void *data, int size)
{
    if (offset < 0 || offset + size > buffer->size())
        return;
    std::memcpy(buffer->data() + offset, data, size_t(size));
}

QJsonArray rectJson(const QRectF &r)
{
    return QJsonArray { r.x(), r.y(), r.width(), r.height() };
}

bool rectFromJson(const QJsonValue &value, QRectF *out)
{
    const QJsonArray a = value.toArray();
    if (a.size() != 4)
        return false;
    for (const QJsonValue &v : a) {
        if (!v.isDouble() || !std::isfinite(v.toDouble()))
            return false;
    }
    *out = QRectF(a.at(0).toDouble(), a.at(1).toDouble(), a.at(2).toDouble(), a.at(3).toDouble());
    return out->width() >= 0.0 && out->height() >= 0.0;
}

// The surface's target as Qt Quick sees it: a non-owning wrapper (the node owns the surface).
class SurfaceTexture final : public QSGTexture
{
public:
    explicit SurfaceTexture(std::shared_ptr<Surface> surface, bool frozen = false)
        : m_surface(std::move(surface)), m_frozen(frozen)
    {
        // Never filtered: the material reads whole texels (texelFetch); the sampler's state is only declared.
        setFiltering(QSGTexture::Nearest);
        setMipmapFiltering(QSGTexture::None);
        setHorizontalWrapMode(QSGTexture::ClampToEdge);
        setVerticalWrapMode(QSGTexture::ClampToEdge);
    }
    qint64 comparisonKey() const override { return qint64(quintptr(rhiTexture())); }
    QRhiTexture *rhiTexture() const override { return m_frozen ? m_surface->resumeTexture() : m_surface->texture(); }
    QSize textureSize() const override { return m_surface->pixelSize(); }
    bool hasAlphaChannel() const override { return true; }
    bool hasMipmaps() const override { return false; }

private:
    std::shared_ptr<Surface> m_surface;
    bool m_frozen;
};

class CompositeMaterial final : public QSGMaterial
{
public:
    CompositeMaterial()
    {
        // Premultiplied content blended by Qt; one node per draw (its block is its own, never merged with another's).
        setFlag(QSGMaterial::Blending | QSGMaterial::NoBatching);
    }
    // N5.7a: an opaque content's node goes in Qt's opaque pass (no blending; Qt blends it anyway below full opacity).
    // Returns whether the flag changed (the node then marks its material dirty, so Qt's renderer files it again).
    bool setOpaque(bool opaque)
    {
        const bool blending = !opaque;
        if (flags().testFlag(QSGMaterial::Blending) == blending)
            return false;
        setFlag(QSGMaterial::Blending, blending);
        return true;
    }
    QSGMaterialType *type() const override
    {
        static QSGMaterialType materialType;
        static QSGMaterialType resumeType;
        return frozen ? &resumeType : &materialType;
    }
    QSGMaterialShader *createShader(QSGRendererInterface::RenderMode renderMode) const override;

    SurfaceTexture *texture = nullptr; // owned by the node
    std::shared_ptr<CompositeStats> stats;
    SurfaceTexture *frozen = nullptr;
    float resumeMix = 1.0f;
    float coverageOn = 1.0f;
    float coverageRadius = 0.0f; // device pixels
    float quarters = 0.0f;
    float coverageRect[4] = {};  // device pixels, item-local
    float sizes[4] = {};         // the item's device pixels, the texture's
    double syncDpr = 1.0;
};

class CompositeShader final : public QSGMaterialShader
{
public:
    explicit CompositeShader(bool resume)
    {
        const QShader vs = shaderFrom(composite_vert_qsb, composite_vert_qsb_size);
        const QShader fs = resume ? shaderFrom(composite_resume_frag_qsb, composite_resume_frag_qsb_size)
                                  : shaderFrom(composite_frag_qsb, composite_frag_qsb_size);
        setShader(VertexStage, vs);
        setShader(FragmentStage, fs);
        reflectOffsets(fs, &m_offsets);
        reflectOffsets(vs, &m_offsets);
    }

    bool updateUniformData(RenderState &state, QSGMaterial *newMaterial, QSGMaterial *oldMaterial) override
    {
        Q_UNUSED(oldMaterial);
        auto *m = static_cast<CompositeMaterial *>(newMaterial);
        QByteArray *buffer = state.uniformData();
        if (m->stats) {
            m->stats->draws.fetchAndAddRelaxed(1);
            const double dpr = double(state.devicePixelRatio());
            m->stats->renderDprMicro.storeRelaxed(qint64(std::llround(dpr * 1e6)));
            if (std::abs(dpr - m->syncDpr) > 1e-4)
                m->stats->dprMismatches.fetchAndAddRelaxed(1);
        }
        if (!m_offsets.valid() || buffer->size() < m_offsets.size) {
            if (m->stats) {
                QMutexLocker lock(&m->stats->mutex);
                m->stats->error = QStringLiteral("the composite shader's block does not reflect its members");
            }
            return false;
        }
        // Every value, every draw: the block's bytes are shared by every material of this shader in Qt's renderer,
        // so another composite's values may be in it (Qt's own materials write theirs each time too).
        const QMatrix4x4 matrix = state.combinedMatrix();
        put(buffer, m_offsets.matrix, matrix.constData(), 64);
        const float opacity = state.opacity();
        put(buffer, m_offsets.opacity, &opacity, 4);
        put(buffer, m_offsets.coverageOn, &m->coverageOn, 4);
        put(buffer, m_offsets.coverageRadius, &m->coverageRadius, 4);
        put(buffer, m_offsets.quarters, &m->quarters, 4);
        put(buffer, m_offsets.coverageRect, m->coverageRect, 16);
        put(buffer, m_offsets.sizes, m->sizes, 16);
        const QRect viewport = state.viewportRect();
        const float viewportValues[4] = { float(viewport.x()), float(viewport.y()), float(viewport.width()),
                                          float(viewport.height()) };
        put(buffer, m_offsets.viewport, viewportValues, 16);
        // 8.0 round 2 (b): a blended draw discards the texels of zero (composite.frag); an opaque one writes them all.
        const float clearDiscard = m->flags().testFlag(QSGMaterial::Blending) ? 1.0f : 0.0f;
        put(buffer, m_offsets.resumeMix, &m->resumeMix, 4);
        put(buffer, m_offsets.clearDiscard, &clearDiscard, 4);
        if (m->stats) {
            const QPointF shift = originShift(matrix, viewport);
            m->stats->originShiftMicroX.storeRelaxed(qint64(std::llround(shift.x() * 1e6)));
            m->stats->originShiftMicroY.storeRelaxed(qint64(std::llround(shift.y() * 1e6)));
        }
        return true;
    }

    void updateSampledImage(RenderState &state, int binding, QSGTexture **texture, QSGMaterial *newMaterial,
                            QSGMaterial *oldMaterial) override
    {
        Q_UNUSED(state);
        Q_UNUSED(oldMaterial);
        auto *m = static_cast<CompositeMaterial *>(newMaterial);
        *texture = binding == 2 ? m->frozen : m->texture;
    }

private:
    CompositeOffsets m_offsets;
};

QSGMaterialShader *CompositeMaterial::createShader(QSGRendererInterface::RenderMode renderMode) const
{
    Q_UNUSED(renderMode);
    return new CompositeShader(frozen != nullptr);
}

class CompositeNode final : public QSGGeometryNode
{
public:
    CompositeNode(std::shared_ptr<WindowSurfaces> registry, std::shared_ptr<CompositeStats> stats)
        : m_geometry(QSGGeometry::defaultAttributes_TexturedPoint2D(), 4),
          m_surface(std::make_shared<Surface>()),
          m_registry(std::move(registry)),
          m_stats(std::move(stats))
    {
        m_texture = new SurfaceTexture(m_surface);
        m_geometry.setDrawingMode(QSGGeometry::DrawTriangleStrip);
        m_material.texture = m_texture;
        m_material.stats = m_stats;
        setGeometry(&m_geometry);
        setMaterial(&m_material);
        m_registry->add(m_surface);
        m_stats->nodes.fetchAndAddRelaxed(1);
        QMutexLocker lock(&m_stats->mutex);
        m_stats->surface = m_surface;
    }

    ~CompositeNode() override
    {
        // Render thread: at the item's removal (Qt's next sync), or at the scene graph's invalidation (the QRhi is
        // still alive in both).
        m_registry->remove(m_surface.get());
        m_surface->release();
        if (m_spectrum) {
            m_surface->setContent(nullptr);
            m_spectrum->releaseRetired(); // the render-thread retire job, for the streams the item retired last
            m_spectrum.reset();           // the source's last owner, when the item is gone: its reader goes here
        }
        if (m_mode) {
            m_surface->setContent(nullptr);
            m_mode->releaseRetired();     // the same for a generic mode's streams
            m_mode.reset();
        }
        delete m_texture;
        m_texture = nullptr;
        m_material.texture = nullptr;
        m_stats->nodes.fetchAndAddRelaxed(-1);
        QMutexLocker lock(&m_stats->mutex);
        m_stats->surface.reset();
    }

    bool isSubtreeBlocked() const override { return !m_drawable; }

    Surface *surface() const { return m_surface.get(); }
    // Leave the steady material and its one sampler alone. Capture only on the leading edge, never
    // re-capture a partly revealed frame if the target was resized or its format changed.
    CompositeMaterial &materialFor(float mix)
    {
        if (mix >= 1.0f) {
            if (m_resuming) {
                setMaterial(&m_material);
                m_surface->endResume();
                m_resuming = false;
            }
            return m_material;
        }
        if (!m_resuming) {
            m_resuming = true;
            if (m_surface->beginResume()) {
                if (!m_frozen) {
                    m_frozen = std::make_unique<SurfaceTexture>(m_surface, true);
                    m_blend = std::make_unique<CompositeMaterial>();
                    m_blend->texture = m_texture;
                    m_blend->frozen = m_frozen.get();
                    m_blend->stats = m_stats;
                }
                setMaterial(m_blend.get());
            } else {
                qWarning("Visualizer resume: no drawn Vulkan target to retain or texture allocation failed");
            }
        }
        if (!m_surface->resumeTexture()) {
            setMaterial(&m_material);
            return m_material;
        }
        m_blend->resumeMix = mix;
        return *m_blend;
    }
    const WindowSurfaces *registry() const { return m_registry.get(); }

    void setRect(const QRectF &rect)
    {
        if (rect == m_rect)
            return;
        m_rect = rect;
        QSGGeometry::updateTexturedRectGeometry(&m_geometry, rect, QRectF(0.0, 0.0, 1.0, 1.0));
        markDirty(QSGNode::DirtyGeometry);
    }

    void setDrawable(bool drawable)
    {
        if (drawable == m_drawable)
            return;
        m_drawable = drawable;
        markDirty(QSGNode::DirtySubtreeBlocked);
    }
    bool drawable() const { return m_drawable; }

    // Render thread, at sync: the item's Spectrum or generic mode (both null: the pattern). The content is made once per
    // source; the item never holds both (CompositeItem::modeRefused).
    void setSources(const std::shared_ptr<SpectrumSource> &spectrum, const std::shared_ptr<ModeSource> &mode)
    {
        if (spectrum == m_spectrum && mode == m_mode)
            return;
        m_spectrum = spectrum;
        m_mode = mode;
        std::shared_ptr<SurfaceContent> content;
        if (mode)
            content = std::make_shared<ModeContent>(mode, m_registry); // N3.8: the window's edges and retire list
        else if (spectrum)
            content = std::make_shared<SpectrumContent>(spectrum);
        m_surface->setContent(content);
    }

private:
    QSGGeometry m_geometry;
    CompositeMaterial m_material;
    bool m_resuming = false;
    std::unique_ptr<SurfaceTexture> m_frozen;
    std::unique_ptr<CompositeMaterial> m_blend;
    std::shared_ptr<Surface> m_surface;
    SurfaceTexture *m_texture = nullptr;
    std::shared_ptr<WindowSurfaces> m_registry;
    std::shared_ptr<CompositeStats> m_stats;
    std::shared_ptr<SpectrumSource> m_spectrum;
    std::shared_ptr<ModeSource> m_mode;
    bool m_drawable = false;
    QRectF m_rect;
};

} // namespace

QSize windowFramebufferPixels(QQuickWindow *window)
{
    return framebufferPixels(window);
}

// ------------------------------------------------------------------------------------------------- CompositeConfig

bool CompositeConfig::update(const QByteArray &json, CompositeConfig *out, QString *error)
{
    QJsonParseError parse;
    const QJsonDocument document = QJsonDocument::fromJson(json, &parse);
    if (parse.error != QJsonParseError::NoError || !document.isObject()) {
        *error = QStringLiteral("the composite's configuration is a JSON object");
        return false;
    }
    const QJsonObject o = document.object();
    CompositeConfig c = *out;
    if (o.contains(QStringLiteral("rect")) && !rectFromJson(o.value(QStringLiteral("rect")), &c.rect)) {
        *error = QStringLiteral("rect is [x, y, width, height], finite and not negative in size");
        return false;
    }
    if (o.contains(QStringLiteral("coverage"))) {
        const QJsonValue coverage = o.value(QStringLiteral("coverage"));
        if (coverage.isNull()) {
            c.coverage = false;
        } else {
            const QJsonObject cover = coverage.toObject();
            const double radius = cover.value(QStringLiteral("radius")).toDouble(-1.0);
            if (!rectFromJson(cover.value(QStringLiteral("rect")), &c.coverageRect) || !std::isfinite(radius)
                || radius < 0.0) {
                *error = QStringLiteral("coverage is null (skipped) or {rect: [x, y, width, height], radius >= 0}");
                return false;
            }
            c.coverage = true;
            c.coverageRadius = radius;
        }
    }
    if (o.contains(QStringLiteral("quarters"))) {
        const int quarters = o.value(QStringLiteral("quarters")).toInt(-1);
        if (quarters < 0 || quarters > 3) {
            *error = QStringLiteral("quarters is 0, 1, 2 or 3");
            return false;
        }
        c.quarters = quarters;
    }
    if (o.contains(QStringLiteral("pattern"))) {
        SurfacePattern pattern;
        c.pattern = o.value(QStringLiteral("pattern")).toString();
        if (!parseSurfacePattern(c.pattern, &pattern)) {
            *error = QStringLiteral("unknown pattern '%1' (texel_id, white)").arg(c.pattern);
            return false;
        }
    }
    if (o.contains(QStringLiteral("surface_format"))) {
        c.surfaceFormat = o.value(QStringLiteral("surface_format")).toString();
        if (c.surfaceFormat != QStringLiteral("rgba8") && c.surfaceFormat != QStringLiteral("rgba16f")) {
            *error = QStringLiteral("unknown surface_format '%1' (rgba8, rgba16f)").arg(c.surfaceFormat);
            return false;
        }
    }
    if (o.contains(QStringLiteral("visible")))
        c.visible = o.value(QStringLiteral("visible")).toBool(true);
    if (o.contains(QStringLiteral("opacity"))) {
        const double opacity = o.value(QStringLiteral("opacity")).toDouble(-1.0);
        if (!(opacity >= 0.0 && opacity <= 1.0)) {
            *error = QStringLiteral("opacity is 0 to 1");
            return false;
        }
        c.opacity = opacity;
    }
    if (o.contains(QStringLiteral("resume_mix"))) {
        const double mix = o.value(QStringLiteral("resume_mix")).toDouble(-1.0);
        if (!(mix >= 0.0 && mix <= 1.0)) {
            *error = QStringLiteral("resume_mix is 0 to 1");
            return false;
        }
        c.resumeMix = mix;
    }
    if (o.contains(QStringLiteral("fade_ms"))) {
        const double fade = o.value(QStringLiteral("fade_ms")).toDouble(-1.0);
        if (!(fade >= 0.0 && fade <= 60000.0)) {
            *error = QStringLiteral("fade_ms is 0 to 60000");
            return false;
        }
        c.fadeMs = fade;
    }
    if (o.contains(QStringLiteral("layer"))) {
        SurfaceLayer layer;
        c.layer = o.value(QStringLiteral("layer")).toString();
        if (!parseSurfaceLayer(c.layer, &layer)) {
            *error = QStringLiteral("unknown layer '%1' (content, background)").arg(c.layer);
            return false;
        }
    }
    if (o.contains(QStringLiteral("opaque"))) {
        const QJsonValue opaque = o.value(QStringLiteral("opaque"));
        if (!opaque.isBool()) {
            *error = QStringLiteral("opaque is true or false");
            return false;
        }
        c.opaque = opaque.toBool();
    }
    if (o.contains(QStringLiteral("pixel_ratio"))) {
        const QJsonValue ratio = o.value(QStringLiteral("pixel_ratio"));
        if (ratio.isNull()) {
            c.pixelRatioX = c.pixelRatioY = 0.0;
        } else {
            const QJsonArray pair = ratio.toArray();
            const double x = pair.size() == 2 ? pair.at(0).toDouble(-1.0) : -1.0;
            const double y = pair.size() == 2 ? pair.at(1).toDouble(-1.0) : -1.0;
            if (!(std::isfinite(x) && std::isfinite(y) && x > 0.0 && y > 0.0)) {
                *error = QStringLiteral("pixel_ratio is null (the window's device pixel ratio) or [x, y], positive");
                return false;
            }
            c.pixelRatioX = x;
            c.pixelRatioY = y;
        }
    }
    *out = c;
    return true;
}

QJsonObject CompositeConfig::toJson() const
{
    QJsonObject o;
    o.insert(QStringLiteral("rect"), rectJson(rect));
    if (coverage) {
        QJsonObject cover;
        cover.insert(QStringLiteral("rect"), rectJson(coverageRect));
        cover.insert(QStringLiteral("radius"), coverageRadius);
        o.insert(QStringLiteral("coverage"), cover);
    } else {
        o.insert(QStringLiteral("coverage"), QJsonValue());
    }
    o.insert(QStringLiteral("quarters"), quarters);
    o.insert(QStringLiteral("pattern"), pattern);
    o.insert(QStringLiteral("surface_format"), surfaceFormat);
    o.insert(QStringLiteral("visible"), visible);
    o.insert(QStringLiteral("opacity"), opacity);
    o.insert(QStringLiteral("resume_mix"), resumeMix);
    o.insert(QStringLiteral("fade_ms"), fadeMs);
    o.insert(QStringLiteral("layer"), layer);
    o.insert(QStringLiteral("opaque"), opaque);
    if (pixelRatioX > 0.0)
        o.insert(QStringLiteral("pixel_ratio"), QJsonArray { pixelRatioX, pixelRatioY });
    else
        o.insert(QStringLiteral("pixel_ratio"), QJsonValue());
    return o;
}

// ------------------------------------------------------------------------------------------------- CompositeItem

CompositeItem::CompositeItem(QQuickItem *parent) : QQuickItem(nullptr), m_stats(std::make_shared<CompositeStats>())
{
    g_liveItems.fetchAndAddRelaxed(1);
    setFlag(QQuickItem::ItemHasContents, true);
    // Parented here, not in QQuickItem's constructor, so this class's itemChange sees the window it enters.
    setParent(parent);
    setParentItem(parent);
}

UnpackedShaders &CompositeItem::unpackedShaders()
{
    if (!m_unpacked)
        m_unpacked = std::make_unique<UnpackedShaders>();
    return *m_unpacked;
}

CompositeItem::~CompositeItem()
{
    if (m_mode)
        m_mode->notifier()->detach(); // N3.8: first, so no queued edge reaches this item and its listener goes here
    if (m_spectrum)
        m_spectrum->unbind(); // retiring at once; the node releases it on the render thread when Qt deletes it
    if (m_mode)
        m_mode->unbind();
    g_liveItems.fetchAndAddRelaxed(-1);
}

std::shared_ptr<ModeSource> CompositeItem::currentOrNewMode()
{
    if (m_mode)
        return m_mode;
    std::shared_ptr<ModeSource> source = std::make_shared<ModeSource>();
    source->notifier()->attach(this); // the job thread's frame requests and the lost edge reach this item
    source->setLabel(m_label);
    return source;                    // kept by the caller only when its call succeeds
}

std::shared_ptr<SpectrumSource> CompositeItem::currentOrNewSpectrum()
{
    if (m_spectrum)
        return m_spectrum;
    std::shared_ptr<SpectrumSource> source = std::make_shared<SpectrumSource>();
    source->setLabel(m_label);
    return source;
}

void CompositeItem::setLabel(const QByteArray &label)
{
    m_label = label;
    if (m_mode)
        m_mode->setLabel(label);
    if (m_spectrum)
        m_spectrum->setLabel(label);
}

std::shared_ptr<ModeSource> CompositeItem::modeSource()
{
    if (!m_mode)
        m_mode = currentOrNewMode();
    return m_mode;
}

bool CompositeItem::texturesLostListener(const std::shared_ptr<TexturesLostListener> &listener, QString *error)
{
    if (modeRefused(error))
        return false;
    modeSource()->notifier()->setListener(listener);
    return true;
}

bool CompositeItem::texturesReadyListener(const std::shared_ptr<TexturesLostListener> &listener, QString *error)
{
    if (modeRefused(error))
        return false;
    modeSource()->notifier()->setReadyListener(listener);
    return true;
}

bool CompositeItem::modeRefused(QString *error) const
{
    if (!m_spectrum)
        return false;
    *error = QStringLiteral("this composite draws Spectrum: a generic mode takes an item of its own");
    return true;
}

bool CompositeItem::spectrumRefused(QString *error) const
{
    if (!m_mode)
        return false;
    *error = QStringLiteral("this composite draws a generic mode: Spectrum takes an item of its own (audit N29 L3)");
    return true;
}

bool CompositeItem::bindMode(const QString &mappingName, const PacketReaderConfig &config, QString *error)
{
    if (modeRefused(error))
        return false;
    std::shared_ptr<ModeSource> source = currentOrNewMode();
    if (!source->bind(mappingName, config, error))
        return false;
    m_mode = source;
    update();
    return true;
}

void CompositeItem::unbindMode()
{
    if (!m_mode)
        return;
    m_mode->unbind();
    update();
}

bool CompositeItem::programMode(const ModeProgram &program, const SettingValues *settings, QString *error)
{
    if (modeRefused(error))
        return false;
    std::shared_ptr<ModeSource> source = currentOrNewMode();
    if (!source->setProgram(program, settings, error))
        return false;
    m_mode = source;
    update();
    return true;
}

bool CompositeItem::settingsMode(const SettingValues &settings, QString *error)
{
    if (!m_mode) {
        *error = QStringLiteral("a mode's settings come after its program");
        return false;
    }
    if (!m_mode->setSettings(settings, error))
        return false;
    update();
    return true;
}

bool CompositeItem::numbersMode(quint64 shape, const double *numbers, qsizetype count, bool *taken, QString *error)
{
    *taken = false;
    if (m_mode && !m_mode->setNumbers(shape, numbers, count, taken, error))
        return false;
    if (*taken)
        update();
    return true;
}

bool CompositeItem::cardMode(const ModeCard &card, QString *error)
{
    if (modeRefused(error))
        return false;
    modeSource()->setCard(card);
    update();
    return true;
}

bool CompositeItem::stillMode(bool still, QString *error)
{
    if (modeRefused(error))
        return false;
    std::shared_ptr<ModeSource> source = currentOrNewMode();
    if (!source->setStill(still, error))
        return false;
    m_mode = source;
    update();
    return true;
}

bool CompositeItem::textureMode(const QByteArray &name, const PixelBytes &pixels, const QSize &size, bool mips,
                                QString *error, bool inFrame, bool halfFloat, bool fullFloat, bool redFloat)
{
    if (modeRefused(error))
        return false;
    if (int(halfFloat) + int(fullFloat) + int(redFloat) > 1) {
        *error = QStringLiteral("texture '%1': one format of half floats, full floats or red floats")
                     .arg(QString::fromLatin1(name));
        return false;
    }
    std::shared_ptr<ModeSource> source = currentOrNewMode();
    const ModeTextureFormat format = redFloat ? ModeTextureFormat::R32F    // ABI 48 (N5.5)
        : fullFloat                           ? ModeTextureFormat::RGBA32F // ABI 37
        : halfFloat                           ? ModeTextureFormat::RGBA16F
                                              : ModeTextureFormat::RGBA8;
    if (!source->setTexture(name, pixels, size, mips, error, inFrame, format))
        return false;
    m_mode = source;
    update();
    return true;
}

bool CompositeItem::fieldMode(const std::shared_ptr<const FieldRecipe> &recipe, const PixelBytes &pixels,
                              const QSize &size, bool inFrame, int deadlineMs, QString *error)
{
    if (modeRefused(error))
        return false;
    std::shared_ptr<ModeSource> source = currentOrNewMode();
    if (!source->setField(recipe, pixels, size, inFrame, deadlineMs, error))
        return false;
    m_mode = source;
    update();
    return true;
}

bool CompositeItem::removeTextureMode(const QByteArray &name, QString *error)
{
    if (!m_mode) {
        *error = QStringLiteral("this composite holds no texture '%1'").arg(QString::fromLatin1(name));
        return false;
    }
    if (!m_mode->removeTexture(name, error))
        return false;
    update();
    return true;
}

bool CompositeItem::meshMode(const QByteArray &name, const QByteArray &declaration, const QByteArray &vertices,
                             const QByteArray &instances, QString *error)
{
    if (modeRefused(error))
        return false;
    std::shared_ptr<ModeSource> source = currentOrNewMode();
    if (!source->setMesh(name, declaration, vertices, instances, error))
        return false;
    m_mode = source;
    update();
    return true;
}

bool CompositeItem::removeMeshMode(const QByteArray &name, QString *error)
{
    if (!m_mode) {
        *error = QStringLiteral("this composite holds no mesh '%1'").arg(QString::fromLatin1(name));
        return false;
    }
    if (!m_mode->removeMesh(name, error))
        return false;
    update();
    return true;
}

bool CompositeItem::bindSpectrum(const QString &mappingName, const PacketReaderConfig &config, QString *error)
{
    if (spectrumRefused(error))
        return false;
    std::shared_ptr<SpectrumSource> source = currentOrNewSpectrum();
    if (!source->bind(mappingName, config, error))
        return false;
    m_spectrum = source;
    update();
    return true;
}

void CompositeItem::unbindSpectrum()
{
    if (!m_spectrum)
        return;
    m_spectrum->unbind();
    update(); // the next sync releases it on the render thread; its last frame stays for the card's fade (N29 r2 L3)
}

bool CompositeItem::presentSpectrum(const SpectrumPresentation &presentation, QString *error)
{
    if (spectrumRefused(error))
        return false;
    m_spectrum = currentOrNewSpectrum();
    m_spectrum->setPresentation(presentation);
    update();
    return true;
}

bool CompositeItem::programSpectrum(const QByteArray &qsb, QString *error)
{
    if (spectrumRefused(error))
        return false;
    SpectrumProgram program;
    if (!SpectrumProgram::fromPack(qsb, &program, error))
        return false;
    m_spectrum = currentOrNewSpectrum();
    if (!m_spectrum->setProgram(program, error))
        return false;
    update();
    return true;
}

bool CompositeItem::settingsSpectrum(const QJsonObject &settings, QString *error)
{
    if (!m_spectrum) {
        *error = QStringLiteral("the Spectrum settings come after its program");
        return false;
    }
    if (!m_spectrum->setSettings(settings, error))
        return false;
    update();
    return true;
}

int CompositeItem::liveItems()
{
    return g_liveItems.loadRelaxed();
}

QSize CompositeItem::windowPixels() const
{
    // GUI thread. Only what the render thread read at the item's last sync (audit N29 round 2, L1: Qt's renderer
    // interface is never queried from here), and only while it is the window's as it is now (M3): a window resized or of
    // another ratio since that sync (taken to a monitor of another scale it can keep its logical size), or a framebuffer
    // that is not the logical size times the device pixel ratio (to the pixel Qt rounds or the platform's extent differs
    // by), is stale and reads invalid until the item's next sync.
    QQuickWindow *w = window();
    QMutexLocker lock(&m_stats->mutex);
    const QSize pixels = m_stats->windowPixels;
    if (!w || !pixels.isValid() || pixels.isEmpty() || m_stats->windowLogical != w->size())
        return QSize();
    const double dpr = m_stats->windowDpr;
    if (!qFuzzyCompare(dpr, double(w->effectiveDevicePixelRatio())))
        return QSize();
    if (!(dpr > 0.0) || std::abs(pixels.width() - m_stats->windowLogical.width() * dpr) > kFramebufferSlack
        || std::abs(pixels.height() - m_stats->windowLogical.height() * dpr) > kFramebufferSlack)
        return QSize();
    return pixels;
}

void CompositeItem::itemChange(ItemChange change, const ItemChangeData &value)
{
    if (change == QQuickItem::ItemSceneChange)
        m_surfaces = value.window ? WindowSurfaces::forWindow(value.window) : nullptr;
    if (change == QQuickItem::ItemDevicePixelRatioHasChanged)
        update();
    QQuickItem::itemChange(change, value);
}

void CompositeItem::apply(const CompositeConfig &config)
{
    const bool shown = isVisible() && !m_fadingOut;
    const bool fading = m_fade && m_fade->state() == QAbstractAnimation::Running;
    m_config = config;
    setX(config.rect.x());
    setY(config.rect.y());
    setWidth(config.rect.width());
    setHeight(config.rect.height());
    if (config.fadeMs > 0.0 && shown != config.visible) {
        // A fade, never a vanish (audit N29 M1): Qt's animation of the item's opacity, driven by the window's own
        // animation driver; a hide completes at the fade's end.
        if (!m_fade) {
            m_fade = new QPropertyAnimation(this, QByteArrayLiteral("opacity"), this);
            QObject::connect(m_fade, &QPropertyAnimation::finished, this, [this]() {
                m_fadingOut = false;
                if (!m_config.visible)
                    setVisible(false);
            });
        }
        m_fade->stop();
        if (config.visible) {
            if (!isVisible())
                setOpacity(0.0);
            setVisible(true);
        }
        m_fadingOut = !config.visible;
        m_fade->setDuration(int(std::lround(config.fadeMs)));
        m_fade->setStartValue(opacity());
        m_fade->setEndValue(config.visible ? config.opacity : 0.0);
        m_fade->start();
    } else if (fading && shown == config.visible) {
        if (config.visible)
            m_fade->setEndValue(config.opacity); // a fade in progress goes on toward the new opacity
    } else {
        // At once (no fade asked): a fade the other way in progress stops here, never completing over this.
        if (fading)
            m_fade->stop();
        m_fadingOut = false;
        setVisible(config.visible);
        setOpacity(config.opacity);
    }
    update();
}

QSGNode *CompositeItem::updatePaintNode(QSGNode *oldNode, UpdatePaintNodeData *data)
{
    Q_UNUSED(data);
    // Render thread, the GUI thread blocked (Qt's sync).
    auto *node = static_cast<CompositeNode *>(oldNode);
    m_stats->syncs.fetchAndAddRelaxed(1);
    QQuickWindow *w = window();
    QRhi *rhi = w ? w->rhi() : nullptr;
    const double dpr = w ? double(w->effectiveDevicePixelRatio()) : 1.0;
    // The window's own logical-to-framebuffer ratio when the owner gave it (rendering/native/composite.py), else dpr.
    const double rx = m_config.pixelRatioX > 0.0 ? double(m_config.pixelRatioX) : dpr;
    const double ry = m_config.pixelRatioY > 0.0 ? double(m_config.pixelRatioY) : dpr;
    const double deviceWidth = width() * rx;
    const double deviceHeight = height() * ry;
    const QSize device(int(std::lround(deviceWidth)), int(std::lround(deviceHeight)));
    SyncFacts facts;
    facts.taken = true;
    facts.dpr = dpr;
    facts.logical = QSizeF(width(), height());
    facts.device = device;
    facts.deviceExact = std::abs(deviceWidth - device.width()) < 1e-3
        && std::abs(deviceHeight - device.height()) < 1e-3;
    facts.windowPixels = framebufferPixels(w);
    QString error;
    if (!rhi || !m_surfaces || device.width() < 1 || device.height() < 1) {
        error = !rhi ? QStringLiteral("no QRhi at sync") : !m_surfaces ? QStringLiteral("not in a window")
                                                                        : QStringLiteral("no device pixels");
    } else if (node && node->registry() != m_surfaces.get()) {
        delete node; // another window's scene graph: start over in this one
        node = nullptr;
    }
    if (error.isEmpty()) {
        if (!node)
            node = new CompositeNode(m_surfaces, m_stats);
        const bool quarterTurn = (m_config.quarters & 1) != 0;
        const QSize texturePixels = quarterTurn ? device.transposed() : device;
        SurfacePattern pattern = SurfacePattern::TexelIdentity;
        parseSurfacePattern(m_config.pattern, &pattern);
        const QRhiTexture::Format format = m_config.surfaceFormat == QStringLiteral("rgba16f") ? QRhiTexture::RGBA16F
                                                                                                 : QRhiTexture::RGBA8;
        if (node->surface()->ensureTarget(rhi, texturePixels, &error, format)) {
            node->surface()->setPattern(pattern);
            SurfaceLayer layer = SurfaceLayer::Content;
            parseSurfaceLayer(m_config.layer, &layer);
            node->surface()->setLayer(layer);   // N5.7a: the frame driver records a background layer first (D5.2)
            // N5.7b: where the target lies in the window's framebuffer (the backdrop's seed reads the layer there), on
            // the pixel grid composite.vert snaps the item's origin to.
            const QPointF sceneOrigin = mapToScene(QPointF(0.0, 0.0));
            node->surface()->setPlacement(QPoint(int(std::floor(sceneOrigin.x() * rx + 0.5)),
                                                 int(std::floor(sceneOrigin.y() * ry + 0.5))),
                                          facts.windowPixels);
            node->setSources(m_spectrum, m_mode);
            // Spectrum's sync (render thread, the GUI blocked): the retired streams released, the stream read at its
            // accept edge, the card taken; the surface records only when one of them changed what it draws. A generic
            // mode's the same (its stream, program and settings).
            if (m_spectrum && m_spectrum->sync())
                node->surface()->markDirty();
            if (m_mode && m_mode->sync())
                node->surface()->markDirty();
            CompositeMaterial &m = node->materialFor(m_config.visible ? float(m_config.resumeMix) : 1.0f);
            m.setOpaque(m_config.opaque);       // N5.7a; markDirty(DirtyMaterial) below files it again in Qt's renderer
            m.coverageOn = m_config.coverage ? 1.0f : 0.0f;
            m.coverageRadius = float(m_config.coverageRadius * qMin(rx, ry));
            m.quarters = float(m_config.quarters);
            m.coverageRect[0] = float(m_config.coverageRect.x() * rx);
            m.coverageRect[1] = float(m_config.coverageRect.y() * ry);
            m.coverageRect[2] = float(m_config.coverageRect.width() * rx);
            m.coverageRect[3] = float(m_config.coverageRect.height() * ry);
            m.sizes[0] = float(device.width());
            m.sizes[1] = float(device.height());
            m.sizes[2] = float(texturePixels.width());
            m.sizes[3] = float(texturePixels.height());
            m.syncDpr = dpr;
            node->markDirty(QSGNode::DirtyMaterial);
            node->setRect(QRectF(0.0, 0.0, width(), height()));
            // Drawn only with a frame driver on the window: without one nothing records the content.
            node->setDrawable(m_surfaces->drivers() > 0);
            facts.placed = true;
            facts.texture = texturePixels;
            facts.coverage = m_config.coverage;
            for (int i = 0; i < 4; ++i)
                facts.coverageRect[i] = m.coverageRect[i];
            facts.coverageRadius = m.coverageRadius;
            facts.drawable = node->drawable();
            facts.blending = m.flags().testFlag(QSGMaterial::Blending);
            facts.layer = node->surface()->layer();
        }
    }
    if (!error.isEmpty() && node) {
        delete node;
        node = nullptr;
    }
    facts.node = node != nullptr;
    QMutexLocker lock(&m_stats->mutex);
    m_stats->sync = facts;
    if (facts.windowPixels.isValid() && w) {
        m_stats->windowPixels = facts.windowPixels;
        m_stats->windowLogical = w->size();
        m_stats->windowDpr = dpr;
    }
    if (!error.isEmpty())
        m_stats->error = error;
    return node;
}

QJsonObject SyncFacts::toJson() const
{
    QJsonObject o;
    if (!taken)
        return o;
    o.insert(QStringLiteral("dpr"), dpr);
    o.insert(QStringLiteral("logical_size"), QJsonArray { logical.width(), logical.height() });
    o.insert(QStringLiteral("device_size"), QJsonArray { device.width(), device.height() });
    o.insert(QStringLiteral("device_size_exact"), deviceExact);
    o.insert(QStringLiteral("window_pixels"),
             windowPixels.isValid() ? QJsonValue(QJsonArray { windowPixels.width(), windowPixels.height() })
                                    : QJsonValue());
    o.insert(QStringLiteral("node"), node);
    if (!placed)
        return o;
    o.insert(QStringLiteral("texture_size"), QJsonArray { texture.width(), texture.height() });
    o.insert(QStringLiteral("coverage_device"),
             coverage ? QJsonValue(QJsonArray { coverageRect[0], coverageRect[1], coverageRect[2], coverageRect[3],
                                                coverageRadius })
                      : QJsonValue());
    o.insert(QStringLiteral("drawable"), drawable);
    o.insert(QStringLiteral("material_blending"), blending);
    o.insert(QStringLiteral("layer"), surfaceLayerName(layer));
    return o;
}

QJsonObject CompositeItem::stateJson() const
{
    QJsonObject o;
    o.insert(QStringLiteral("config"), m_config.toJson());
    o.insert(QStringLiteral("in_window"), window() != nullptr);
    o.insert(QStringLiteral("shown"), isVisible());      // the item as it is now (a fade in progress included)
    o.insert(QStringLiteral("shown_opacity"), opacity());
    o.insert(QStringLiteral("fading"), m_fade && m_fade->state() == QAbstractAnimation::Running);
    o.insert(QStringLiteral("syncs"), m_stats->syncs.loadRelaxed());
    o.insert(QStringLiteral("draws"), m_stats->draws.loadRelaxed());
    o.insert(QStringLiteral("dpr_mismatches"), m_stats->dprMismatches.loadRelaxed());
    o.insert(QStringLiteral("render_dpr"), double(m_stats->renderDprMicro.loadRelaxed()) / 1e6);
    o.insert(QStringLiteral("origin_shift"), QJsonArray { double(m_stats->originShiftMicroX.loadRelaxed()) / 1e6,
                                                          double(m_stats->originShiftMicroY.loadRelaxed()) / 1e6 });
    o.insert(QStringLiteral("nodes"), m_stats->nodes.loadRelaxed());
    QMutexLocker lock(&m_stats->mutex);
    o.insert(QStringLiteral("sync"), m_stats->sync.toJson());
    o.insert(QStringLiteral("error"), m_stats->error);
    const std::shared_ptr<Surface> surface = m_stats->surface.lock();
    QJsonObject s;
    if (surface) {
        s.insert(QStringLiteral("passes_recorded"), surface->passesRecorded());
        s.insert(QStringLiteral("kept_records"), surface->keptRecords());
        s.insert(QStringLiteral("layer"), surfaceLayerName(surface->layer()));
        s.insert(QStringLiteral("clears"), surface->clears());
        s.insert(QStringLiteral("live_resources"), surface->liveResources());
        s.insert(QStringLiteral("dirty"), surface->dirty());
        s.insert(QStringLiteral("last_prime"), surface->lastPrime());
    }
    o.insert(QStringLiteral("surface"), surface ? QJsonValue(s) : QJsonValue());
    o.insert(QStringLiteral("spectrum"), m_spectrum ? QJsonValue(m_spectrum->stateJson()) : QJsonValue());
    o.insert(QStringLiteral("mode"), m_mode ? QJsonValue(m_mode->stateJson()) : QJsonValue());
    return o;
}

} // namespace srpss_core
