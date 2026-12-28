#include "probe_pass_harness.h"
#include "frame_work.h"
#include "gl_sampler_state.h"

#include "conventions.h"
#include "core_shader_files.h" // shaders/*.{vert,frag} with the conventions include, baked by qsb
#include "pipeline_door.h"
#include "targets.h"
#include "rhi_owned.h"

#include <rhi/qrhi.h>
#include <rhi/qshader.h>

#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QList>
#include <QtCore/QStringList>
#include <QtGui/QColor>
#include <QtGui/QMatrix4x4>

#include <cstring>

namespace srpss_core {

namespace {

constexpr int kFloatsPerVertex = 8; // position (vec4), colour (vec4)

struct ProbeBlock
{
    float uploaded[16];
    float targetSize[4];
};
static_assert(sizeof(ProbeBlock) == 80, "std140 Probe block");

QJsonArray matrixJson(const QMatrix4x4 &m)
{
    QJsonArray out;
    const float *d = m.constData(); // column-major, as a std140 mat4
    for (int i = 0; i < 16; ++i)
        out.append(double(d[i]));
    return out;
}

QJsonArray pointsJson(const QList<float> &xy)
{
    QJsonArray out;
    for (qsizetype i = 0; i + 1 < xy.size(); i += 2)
        out.append(QJsonArray { double(xy[i]), double(xy[i + 1]) });
    return out;
}

QJsonArray colourJson(const float c[4])
{
    return QJsonArray { double(c[0]), double(c[1]), double(c[2]), double(c[3]) };
}

} // namespace

// ------------------------------------------------------------------------------------------------- the configuration

bool ProbeConfig::fromJson(const QByteArray &json, ProbeConfig *out, QString *error)
{
    ProbeConfig c;
    const QJsonObject o = QJsonDocument::fromJson(json).object();
    c.width = o.value(QStringLiteral("width")).toInt(c.width);
    c.height = o.value(QStringLiteral("height")).toInt(c.height);
    c.correction = o.value(QStringLiteral("correction")).toString(c.correction);
    c.frontFace = o.value(QStringLiteral("front_face")).toString(c.frontFace);
    c.fragmentFlip = o.value(QStringLiteral("fragment_flip")).toInt(c.fragmentFlip);
    c.ndcFlip = o.value(QStringLiteral("ndc_flip")).toInt(c.ndcFlip);
    if (c.width < 8 || c.height < 8 || c.width > 4096 || c.height > 4096) {
        *error = QStringLiteral("the probe target is 8 to 4096 pixels a side");
        return false;
    }
    if (c.correction != QLatin1String("target") && c.correction != QLatin1String("none")) {
        *error = QStringLiteral("unknown correction '%1' (target, none)").arg(c.correction);
        return false;
    }
    const QStringList faces = { QStringLiteral("rule"), QStringLiteral("rule_uncorrected"), QStringLiteral("ccw"),
                                QStringLiteral("cw") };
    if (!faces.contains(c.frontFace)) {
        *error = QStringLiteral("unknown front face '%1' (%2)").arg(c.frontFace, faces.join(QStringLiteral(", ")));
        return false;
    }
    if (c.fragmentFlip < -1 || c.fragmentFlip > 1 || c.ndcFlip < -1 || c.ndcFlip > 1) {
        *error = QStringLiteral("a forced flip is -1 (the target's), 0 or 1");
        return false;
    }
    *out = c;
    return true;
}

QJsonObject ProbeConfig::toJson() const
{
    QJsonObject o;
    o.insert(QStringLiteral("width"), width);
    o.insert(QStringLiteral("height"), height);
    o.insert(QStringLiteral("correction"), correction);
    o.insert(QStringLiteral("front_face"), frontFace);
    o.insert(QStringLiteral("fragment_flip"), fragmentFlip);
    o.insert(QStringLiteral("ndc_flip"), ndcFlip);
    return o;
}

// ------------------------------------------------------------------------------------------------- the pass

struct ProbePass::Resources
{
    QRhi *rhi = nullptr;
    ColorTarget target;
    RhiOwned<QRhiBuffer> vertices;
    RhiOwned<QRhiBuffer> uniforms;
    RhiOwned<QRhiBuffer> conventions;
    RhiOwned<QRhiShaderResourceBindings> srb;
    RhiOwned<QRhiGraphicsPipeline> fill;
    RhiOwned<QRhiGraphicsPipeline> cullCcw;
    RhiOwned<QRhiGraphicsPipeline> cullCw;
    QRhiResourceUpdateBatch *initialUpdates = nullptr; // consumed by the first pass
    bool clockwise = false;
    QRhiReadbackResult readback;
};

ProbePass::ProbePass(const ProbeConfig &config) : m_config(config) {}

ProbePass::~ProbePass()
{
    // release() ran on the render thread (the driver's contract); whatever is left is dropped without the QRhi only
    // when the QRhi already released it (a lost device's rule), never while a readback is pending.
    if (m_res && m_res->initialUpdates)
        m_res->initialUpdates->release();
}

bool ProbePass::ensure(QRhi *rhi, QString *error)
{
    if (m_res && m_res->rhi == rhi)
        return true;
    if (m_res) {
        *error = QStringLiteral("the probe was created on another QRhi");
        return false;
    }
    auto res = std::make_unique<Resources>();
    res->rhi = rhi;
    const int w = m_config.width;
    const int h = m_config.height;
    if (!createColorTarget(rhi, QSize(w, h), QByteArrayLiteral("srpss core probe target"), &res->target, error))
        return false;

    const QShader vs = shaderFrom(probe_vert_qsb, probe_vert_qsb_size);
    const QShader fs = shaderFrom(probe_frag_qsb, probe_frag_qsb_size);
    if (!vs.isValid() || !fs.isValid()) {
        *error = QStringLiteral("the probe's baked shaders are not valid");
        return false;
    }

    // Rule 1 with F1: the item matrix in OpenGL form (item pixels, y down, origin top-left; Y-down like Qt Quick's), and
    // the matrix as uploaded, corrected exactly once.
    QMatrix4x4 glForm;
    glForm.ortho(0.0f, float(w), float(h), 0.0f, -1.0f, 1.0f);
    UploadMatrix upload(glForm);
    const QMatrix4x4 correction = targetCorrection(rhi);
    QJsonValue refused = QJsonValue::Null;
    if (m_config.correction == QLatin1String("target")) {
        upload.correct(correction);
        const QMatrix4x4 before = upload.matrix();
        refused = !upload.correct(correction) && upload.matrix() == before;
    }
    // Rule 4 with F3: the front face from the uploaded matrix (the options are negative controls).
    const bool ndcYUp = rhi->isYUpInNDC();
    if (m_config.frontFace == QLatin1String("rule"))
        res->clockwise = frontFaceClockwise(upload.matrix(), ndcYUp);
    else if (m_config.frontFace == QLatin1String("rule_uncorrected"))
        res->clockwise = frontFaceClockwise(glForm, ndcYUp);
    else
        res->clockwise = m_config.frontFace == QLatin1String("cw");
    // F1, F2: the target's conventions block (forced values are negative controls).
    ConventionsBlock block = targetConventions(rhi);
    if (m_config.fragmentFlip >= 0)
        block.fragmentFlip = float(m_config.fragmentFlip);
    if (m_config.ndcFlip >= 0)
        block.ndcFlip = float(m_config.ndcFlip);

    // Geometry in item pixels: the background quad, then the front (left) and the back (right) triangle.
    const float W = float(w);
    const float H = float(h);
    const float background[4] = { 0.0f, 0.0f, 0.0f, -1.0f };
    const float frontColour[4] = { 0.0f, 1.0f, 1.0f, 0.0f };
    const float backColour[4] = { 1.0f, 0.0f, 0.0f, 0.0f };
    const QList<float> quad = { 0.0f, 0.0f, W, 0.0f, 0.0f, H, W, 0.0f, W, H, 0.0f, H };
    const QList<float> front = { 0.0625f * W, 0.1f * H, 0.0625f * W, 0.45f * H, 0.375f * W, 0.1f * H };
    const QList<float> back = { 0.625f * W, 0.1f * H, 0.9375f * W, 0.1f * H, 0.625f * W, 0.45f * H };
    QList<float> vertexData;
    auto append = [&vertexData](const QList<float> &xy, const float colour[4]) {
        for (qsizetype i = 0; i + 1 < xy.size(); i += 2) {
            vertexData << xy[i] << xy[i + 1] << 0.0f << 1.0f;
            vertexData << colour[0] << colour[1] << colour[2] << colour[3];
        }
    };
    append(quad, background);
    append(front, frontColour);
    append(back, backColour);
    const quint32 vertexBytes = quint32(vertexData.size() * sizeof(float));

    ProbeBlock probe = {};
    std::memcpy(probe.uploaded, upload.matrix().constData(), sizeof(probe.uploaded));
    probe.targetSize[0] = W;
    probe.targetSize[1] = H;

    res->vertices.reset(rhi->newBuffer(QRhiBuffer::Immutable, QRhiBuffer::VertexBuffer, vertexBytes));
    res->uniforms.reset(rhi->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, sizeof(ProbeBlock)));
    res->conventions.reset(rhi->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer,
                                          sizeof(ConventionsBlock)));
    res->vertices->setName(QByteArrayLiteral("srpss core probe vertices"));
    res->uniforms->setName(QByteArrayLiteral("srpss core probe block"));
    res->conventions->setName(QByteArrayLiteral("srpss core probe conventions block"));
    if (!res->vertices->create() || !res->uniforms->create() || !res->conventions->create()) {
        *error = QStringLiteral("the probe's buffers could not be created");
        return false;
    }
    res->srb.reset(rhi->newShaderResourceBindings());
    res->srb->setName(QByteArrayLiteral("srpss core probe bindings"));
    res->srb->setBindings({
        QRhiShaderResourceBinding::uniformBuffer(
            0, QRhiShaderResourceBinding::VertexStage | QRhiShaderResourceBinding::FragmentStage,
            res->uniforms.get()),
        QRhiShaderResourceBinding::uniformBuffer(kConventionsBinding, QRhiShaderResourceBinding::FragmentStage,
                                                 res->conventions.get()) });
    if (!res->srb->create()) {
        *error = QStringLiteral("the probe's bindings could not be created");
        return false;
    }

    auto pipeline = [&](QRhiGraphicsPipeline::CullMode cull, QRhiGraphicsPipeline::FrontFace face,
                        const QByteArray &name) {
        RhiOwned<QRhiGraphicsPipeline> ps { doorGraphicsPipeline(rhi) };
        ps->setName(name);
        ps->setTargetBlends({ QRhiGraphicsPipeline::TargetBlend() }); // blending off
        ps->setShaderStages({ { QRhiShaderStage::Vertex, vs }, { QRhiShaderStage::Fragment, fs } });
        QRhiVertexInputLayout layout;
        layout.setBindings({ { quint32(kFloatsPerVertex * sizeof(float)) } });
        layout.setAttributes({ { 0, 0, QRhiVertexInputAttribute::Float4, 0 },
                               { 0, 1, QRhiVertexInputAttribute::Float4, quint32(4 * sizeof(float)) } });
        ps->setVertexInputLayout(layout);
        ps->setCullMode(cull);
        ps->setFrontFace(face);
        ps->setShaderResourceBindings(res->srb.get());
        ps->setRenderPassDescriptor(res->target.renderPass.get());
        if (!createPipeline(ps.get()))
            ps.reset();
        return ps;
    };
    // Pipelines are prebuilt per front face (rule 4: two variants of every culling pass), chosen, never switched in a
    // frame by state.
    res->fill = pipeline(QRhiGraphicsPipeline::None, QRhiGraphicsPipeline::CCW,
                         QByteArrayLiteral("srpss core probe fill"));
    res->cullCcw = pipeline(QRhiGraphicsPipeline::Back, QRhiGraphicsPipeline::CCW,
                            QByteArrayLiteral("srpss core probe cull ccw"));
    res->cullCw = pipeline(QRhiGraphicsPipeline::Back, QRhiGraphicsPipeline::CW,
                           QByteArrayLiteral("srpss core probe cull cw"));
    if (!res->fill || !res->cullCcw || !res->cullCw) {
        *error = QStringLiteral("the probe's pipelines could not be created");
        return false;
    }

    // Written once, at creation (the block's values belong to the target and never change for it).
    res->initialUpdates = rhi->nextResourceUpdateBatch();
    uploadStaticBufferCounted(res->initialUpdates, res->vertices.get(), 0, vertexBytes, vertexData.constData());
    updateDynamicBufferCounted(res->initialUpdates, res->uniforms.get(), 0, sizeof(ProbeBlock), &probe);
    updateDynamicBufferCounted(res->initialUpdates, res->conventions.get(), 0, sizeof(ConventionsBlock), &block);

    QJsonObject facts;
    facts.insert(QStringLiteral("config"), m_config.toJson());
    facts.insert(QStringLiteral("backend"), QString::fromLatin1(rhi->backendName()));
    facts.insert(QStringLiteral("device"), QString::fromUtf8(rhi->driverInfo().deviceName));
    facts.insert(QStringLiteral("is_y_up_in_ndc"), ndcYUp);
    facts.insert(QStringLiteral("is_y_up_in_framebuffer"), rhi->isYUpInFramebuffer());
    facts.insert(QStringLiteral("clip_space_corr"), matrixJson(rhi->clipSpaceCorrMatrix()));
    facts.insert(QStringLiteral("target_correction"), matrixJson(correction));
    facts.insert(QStringLiteral("gl_form"), matrixJson(glForm));
    facts.insert(QStringLiteral("uploaded"), matrixJson(upload.matrix()));
    facts.insert(QStringLiteral("corrected"), upload.corrected());
    facts.insert(QStringLiteral("double_correction_refused"), refused);
    facts.insert(QStringLiteral("front_face"), res->clockwise ? QStringLiteral("cw") : QStringLiteral("ccw"));
    facts.insert(QStringLiteral("front_face_rule_on_uploaded"),
                 frontFaceClockwise(upload.matrix(), ndcYUp) ? QStringLiteral("cw") : QStringLiteral("ccw"));
    facts.insert(QStringLiteral("conventions_binding"), kConventionsBinding);
    facts.insert(QStringLiteral("conventions_block"), QJsonArray { double(block.fragmentFlip), double(block.ndcFlip),
                                                                   double(block.clipTopDown), double(block.clipDepthZeroToOne) });
    facts.insert(QStringLiteral("size"), QJsonArray { w, h });
    facts.insert(QStringLiteral("front_triangle"), pointsJson(front));
    facts.insert(QStringLiteral("back_triangle"), pointsJson(back));
    facts.insert(QStringLiteral("front_colour"), colourJson(frontColour));
    facts.insert(QStringLiteral("back_colour"), colourJson(backColour));
    m_facts = facts;
    m_res = std::move(res);
    m_live.storeRelaxed(10); // texture, render target, pass descriptor, three buffers, bindings, three pipelines
    return true;
}

bool ProbePass::record(QRhi *rhi, QRhiCommandBuffer *cb, bool readback, qint64 frame, QString *error)
{
    if (!rhi || !cb) {
        *error = QStringLiteral("no QRhi or command buffer in this frame");
        return false;
    }
    if (!ensure(rhi, error))
        return false;
    Resources &r = *m_res;
    primeForLoad(rhi, cb, r.target.texture.get()); // rule C: at creation and after a readback
    QRhiResourceUpdateBatch *updates = r.initialUpdates;
    r.initialUpdates = nullptr;
    // The target keeps its contents (rule B): the background quad covers it, so nothing of an earlier frame survives.
    beginPassCounted(cb, r.target.renderTarget.get(), QColor(0, 0, 0, 255), { 1.0f, 0 }, updates);
    const QSize size = r.target.texture->pixelSize();
    const QRhiViewport viewport(0, 0, float(size.width()), float(size.height()));
    const QRhiCommandBuffer::VertexInput input(r.vertices.get(), 0);
    setGraphicsPipelineAdopting(cb, r.fill.get());
    cb->setViewport(viewport);
    cb->setShaderResources();
    cb->setVertexInput(0, 1, &input);
    drawCounted(cb, 6);
    setGraphicsPipelineAdopting(cb, r.clockwise ? r.cullCw.get() : r.cullCcw.get());
    cb->setViewport(viewport);
    cb->setShaderResources();
    cb->setVertexInput(0, 1, &input);
    drawCounted(cb, 6, 1, 6, 0);

    QRhiResourceUpdateBatch *readbacks = nullptr;
    bool started = false;
    {
        QMutexLocker lock(&m_mutex);
        if (readback && !m_pending) {
            m_pending = true;
            m_pendingFrame = frame;
            started = true;
        }
    }
    if (started) {
        r.readback.data.clear();
        r.readback.completed = [this]() {
            // On the render thread, from inside the QRhi, once the GPU wrote the data.
            QMutexLocker lock(&m_mutex);
            m_resultFacts = m_facts;
            m_resultRgba = m_res ? m_res->readback.data : QByteArray();
            m_resultWidth = m_res ? m_res->readback.pixelSize.width() : 0;
            m_resultHeight = m_res ? m_res->readback.pixelSize.height() : 0;
            m_resultFrame = m_pendingFrame;
            m_hasResult = true;
            m_pending = false;
        };
        readbacks = rhi->nextResourceUpdateBatch();
        readBackTextureCounted(readbacks, QRhiReadbackDescription(r.target.texture.get()), &r.readback);
    }
    endPassCounted(cb, readbacks);
    return true;
}

bool ProbePass::readbackPending() const
{
    QMutexLocker lock(&m_mutex);
    return m_pending;
}

bool ProbePass::release(QRhi *rhi, bool outsideFrame)
{
    if (!m_res)
        return true;
    if (readbackPending()) {
        if (!outsideFrame || !rhi)
            return false; // the QRhi still writes into our readback: released once it completed
        rhi->finish();    // outside a frame: completes the readback (it calls `completed`)
        if (readbackPending())
            return false;
    }
    if (m_res->initialUpdates) {
        m_res->initialUpdates->release();
        m_res->initialUpdates = nullptr;
    }
    m_res->cullCw.reset();
    m_res->cullCcw.reset();
    m_res->fill.reset();
    m_res->srb.reset();
    m_res->conventions.reset();
    m_res->uniforms.reset();
    m_res->vertices.reset();
    m_res->target.reset();
    m_res.reset();
    m_live.storeRelaxed(0);
    return true;
}

int ProbePass::liveResources() const
{
    return m_live.loadRelaxed();
}

bool ProbePass::takeResult(QJsonObject *facts, QByteArray *rgba, int *width, int *height, qint64 *frame)
{
    QMutexLocker lock(&m_mutex);
    if (!m_hasResult)
        return false;
    *facts = m_resultFacts;
    *rgba = m_resultRgba;
    *width = m_resultWidth;
    *height = m_resultHeight;
    *frame = m_resultFrame;
    m_hasResult = false;
    return true;
}

} // namespace srpss_core
