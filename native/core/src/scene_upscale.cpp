#include "scene_upscale.h"

#include "core_shader_files.h" // shaders/upscale_fade.comp
#include "frame_work.h"
#include "gl_sampler_state.h"
#include "harness_switches.h"
#include "pipeline_door.h"
#include "upscalers.h"
#include "vulkan_context.h" // the views' and features' deferred release

#include <rhi/qrhi.h>
#include <rhi/qrhi_platform.h>
#include <rhi/qshader.h>

#include <QtCore/QJsonObject>
#include <QtGui/QVulkanFunctions>
#include <QtGui/QVulkanInstance>

#include <vulkan/vulkan.h>

#include <cmath>
#include <initializer_list>
#include <optional>
#include <utility>

namespace srpss_core {

namespace {

// The texture formats the step reads and writes (the parse admits only these).
VkFormat vulkanFormat(QRhiTexture *texture)
{
    switch (texture->format()) {
    case QRhiTexture::RGBA16F:
        return VK_FORMAT_R16G16B16A16_SFLOAT;
    case QRhiTexture::D32F:
        return VK_FORMAT_D32_SFLOAT;
    default:
        return VK_FORMAT_UNDEFINED;
    }
}

VkImageMemoryBarrier imageBarrier(QRhiTexture *texture, bool depth, VkImageLayout to)
{
    const QRhiTexture::NativeTexture native = texture->nativeTexture();
    VkImageMemoryBarrier b = {};
    b.sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER;
    b.srcAccessMask = VK_ACCESS_MEMORY_WRITE_BIT;
    b.dstAccessMask = VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT;
    b.oldLayout = VkImageLayout(native.layout);
    b.newLayout = to;
    b.srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
    b.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
    b.image = reinterpret_cast<VkImage>(quintptr(native.object));
    b.subresourceRange.aspectMask = depth ? VK_IMAGE_ASPECT_DEPTH_BIT : VK_IMAGE_ASPECT_COLOR_BIT;
    b.subresourceRange.levelCount = 1;
    b.subresourceRange.layerCount = 1;
    return b;
}

// shaders/upscale_fade.comp's block (std140).
struct UpscaleFadeBlock
{
    qint32 rect[4];   // the card's first pixel in the out, its size
    float jitter[4];  // xy: the jitter in the scene's uv
    float share[4];   // x: the method's share
};
static_assert(sizeof(UpscaleFadeBlock) == 48);

QLatin1String upscaleStepName(UpscaleStep step)
{
    switch (step) {
    case UpscaleStep::Method:
        return QLatin1String("method");
    case UpscaleStep::LiftForNow:
        return QLatin1String("lift_for_now");
    case UpscaleStep::Lift:
        break;
    }
    return QLatin1String("lift");
}

} // namespace

// ------------------------------------------------------------------------------------------------- the rule

int upscaleJitterPhases(const QSize &render, const QSize &card)
{
    const double renderArea = qMax(1.0, double(render.width()) * double(render.height()));
    return qMax(8, int(std::ceil(8.0 * double(card.width()) * double(card.height()) / renderArea)));
}

UpscaleStep UpscaleRule::next(const UpscaleAsk &ask, UpscaleHold hold, bool waitReady, qint64 nowNs)
{
    if (!m_asked || !(ask == m_ask)) {
        // A content's first size, and another method at the size it has, are no size changes: made at once.
        const bool resized = m_asked && (ask.render != m_ask.render || ask.card != m_ask.card);
        m_settledNs = resized ? nowNs + kUpscaleSettleNs : nowNs;
        m_ask = ask;
        m_asked = true;
        m_refused = false;
    }
    if (m_refused || hold == UpscaleHold::Failed)
        return UpscaleStep::Lift;
    if (hold == UpscaleHold::Pending || (!waitReady && nowNs < m_settledNs))
        return UpscaleStep::LiftForNow;
    return UpscaleStep::Method;
}

float UpscaleRule::share() const
{
    return m_fading ? qMin(1.0f, float(m_drawn + 1) / float(kUpscaleFadeRecords + 1)) : 1.0f;
}

void UpscaleRule::drew()
{
    m_step = UpscaleStep::Method;
    if (m_drawn < (1 << 20))
        ++m_drawn;
}

void UpscaleRule::lifted(UpscaleStep step)
{
    // One frame lifted because another thread held the lock is no takeover: the method is back whole at the next, as
    // before. Unless a fade was under way: it starts again, from the picture just shown.
    m_fading = step != UpscaleStep::Method || share() < 1.0f;
    m_drawn = 0;
    m_step = step;
}

void UpscaleRule::restart()
{
    m_fading = false;
    m_drawn = 0;
}

bool UpscaleRule::asksRecord() const
{
    // A whole round of the jitter, after the fade that shortens it.
    return m_step != UpscaleStep::Lift
        && m_drawn < upscaleJitterPhases(m_ask.render, m_ask.card) + (m_fading ? kUpscaleFadeRecords : 0);
}

QJsonArray upscaleSteps(const QJsonArray &records)
{
    const auto sizeOf = [](const QJsonValue &value) {
        const QJsonArray side = value.toArray();
        return QSize(side.at(0).toInt(), side.at(1).toInt());
    };
    UpscaleRule rule;
    std::optional<UpscaleAsk> made;
    QJsonArray steps;
    for (int i = 0; i < int(records.size()); ++i) {
        const QJsonObject o = records.at(i).toObject();
        UpscaleAsk ask;
        if (o.value(QStringLiteral("method")).toString() == QLatin1String("fsr"))
            ask.method = UpscaleMethod::Fsr;
        ask.model = o.value(QStringLiteral("model")).toInt(kDlssModelDefault);
        ask.render = sizeOf(o.value(QStringLiteral("render")));
        ask.card = sizeOf(o.value(QStringLiteral("card")));
        const QString hold = o.value(QStringLiteral("hold")).toString();
        UpscaleStep step = rule.next(ask,
                                     hold == QLatin1String("pending")  ? UpscaleHold::Pending
                                     : hold == QLatin1String("failed") ? UpscaleHold::Failed
                                                                       : UpscaleHold::Ready,
                                     o.value(QStringLiteral("wait_ready")).toBool(),
                                     qint64(o.value(QStringLiteral("ms")).toDouble() * 1000000.0));
        bool draws = step == UpscaleStep::Method && !o.value(QStringLiteral("busy")).toBool();
        bool makes = false;
        bool refused = false;
        if (draws && !(made.has_value() && *made == ask)) {
            if (o.value(QStringLiteral("refuse")).toBool()) {
                made.reset();
                rule.refuse();
                refused = true;
                step = UpscaleStep::Lift;
                draws = false;
            } else {
                made = ask;
                makes = true;
            }
        }
        const float share = draws ? rule.share() : 0.0f;
        if (draws)
            rule.drew();
        else
            rule.lifted(step);
        steps.append(QJsonObject { { QStringLiteral("step"), upscaleStepName(step) },
                                   { QStringLiteral("draws"), draws },
                                   { QStringLiteral("makes"), makes },
                                   { QStringLiteral("refused"), refused },
                                   { QStringLiteral("share"), double(share) },
                                   { QStringLiteral("asks"), rule.asksRecord() } });
    }
    return steps;
}

// ------------------------------------------------------------------------------------------------- the step

SceneUpscale::~SceneUpscale()
{
    m_scratch = nullptr;                    // retired (deleteLater) as the content's own targets go
    release(0);
}

void SceneUpscale::retireView(View &view, qint64 edge)
{
    if (view.view && m_functions && m_device) {
        RawVulkanObject object;
        object.device = m_device;
        object.functions = m_functions;
        object.kind = RawVulkanKind::ImageView;
        object.handle = view.view;
        deferRawVulkanDestroy(object, edge);
    }
    view = View();
}

void SceneUpscale::release(qint64 edge)
{
    for (View &view : m_views)
        retireView(view, edge);
    if (m_feature && m_functions && m_device) {
        RawVulkanObject object;
        object.device = m_device;
        object.functions = m_functions;
        object.kind = RawVulkanKind::NgxFeature;
        object.handle = quint64(reinterpret_cast<quintptr>(m_feature));
        deferRawVulkanDestroy(object, edge);
    }
    m_feature = nullptr;
    if (m_fsr && m_functions && m_device) {
        RawVulkanObject object;
        object.device = m_device;
        object.functions = m_functions;
        object.kind = RawVulkanKind::FfxContext;
        object.handle = quint64(reinterpret_cast<quintptr>(m_fsr));
        deferRawVulkanDestroy(object, edge);
    }
    m_fsr = nullptr;
    m_fsrMaxRender = QSize();
    m_fsrMaxOut = QSize();
    m_scratch = nullptr;                    // retired (deleteLater): QRhi releases it after the frames in flight
    releaseFade();
    m_render = QSize();
    m_card = QSize();
    m_reset = true;
    m_rule.restart();
    m_device = 0;                           // nothing of it is held: its end frees the table, and its number may return
    m_functions = nullptr;
}

void SceneUpscale::releaseFade()
{
    m_fadePipeline = nullptr;               // first: it names the bindings
    m_fadeBindings = nullptr;
    m_fadeSampler = nullptr;
    m_fadeBlock = nullptr;
    m_fadeScene = nullptr;
    m_fadeOut = nullptr;
}

void SceneUpscale::refuse(const SceneUpscaleFrame &f, const QString &why)
{
    m_rule.refuse();
    noteUpscaleRefusal(f.method, f.render, f.card, why);
}

bool SceneUpscale::ensureView(int index, QRhiTexture *texture, quint64 objects, qint64 edge, QString *error)
{
    View &view = m_views[index];
    const quint64 image = quint64(texture->nativeTexture().object);
    const bool sameImage = view.view && view.image == image;
    if (sameImage && view.objects == objects)
        return true;
    retireView(view, edge); // the target was made again (a resize): its old image's view goes with the frames using it
    VkImageViewCreateInfo info = {};
    info.sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO;
    info.image = reinterpret_cast<VkImage>(quintptr(image));
    info.viewType = VK_IMAGE_VIEW_TYPE_2D;
    info.format = vulkanFormat(texture);
    info.subresourceRange.aspectMask = texture->format() == QRhiTexture::D32F ? VK_IMAGE_ASPECT_DEPTH_BIT
                                                                              : VK_IMAGE_ASPECT_COLOR_BIT;
    info.subresourceRange.levelCount = 1;
    info.subresourceRange.layerCount = 1;
    VkImageView made = VK_NULL_HANDLE;
    const VkResult result = m_functions->vkCreateImageView(reinterpret_cast<VkDevice>(quintptr(m_device)), &info,
                                                           nullptr, &made);
    if (result != VK_SUCCESS || !made) {
        *error = QStringLiteral("the upscale step could not make a view of '%1' (VkResult %2)")
                     .arg(QString::fromLatin1(texture->name())).arg(int(result));
        return false;
    }
    view.image = image;
    view.view = quint64(reinterpret_cast<quintptr>(made));
    view.objects = objects;
    noteUpscaleView(index, objects, sameImage);
    return true;
}

bool SceneUpscale::record(QRhi *rhi, QRhiCommandBuffer *cb, const SceneUpscaleFrame &f, qint64 edge, QString *error)
{
    if (!rhi || rhi->backend() != QRhi::Vulkan) {
        *error = QStringLiteral("the upscale step runs on Vulkan only");
        return false;
    }
    if (!f.colour || !f.depth || !f.motion || !f.out || f.render.isEmpty() || f.card.isEmpty()) {
        *error = QStringLiteral("the upscale step has no inputs or out this frame");
        return false;
    }
    const auto *handles = static_cast<const QRhiVulkanNativeHandles *>(rhi->nativeHandles());
    if (!handles || !handles->dev || !handles->inst) {
        *error = QStringLiteral("the upscale step found no Vulkan device");
        return false;
    }
    QVulkanInstance *instance = handles->inst;
    const quint64 device = quint64(reinterpret_cast<quintptr>(handles->dev));
    // Another device (after a loss) or method (ABI 79: a program change): nothing of the old one is reused.
    if (m_device && (m_device != device || f.method != m_method))
        release(edge);
    if (!m_device) {
        m_device = device;
        m_functions = instance->deviceFunctions(handles->dev);
        m_method = f.method;
    }
    if (!m_functions) {
        *error = QStringLiteral("the upscale step found no device functions");
        return false;
    }
    // P3: the frame decide() chose: the method only where it is ready on the device and its lock is free now (taken
    // since by another thread: this frame is lifted, its jitter half a render pixel at most, the history restarting).
    m_drewStep = true;
    std::optional<UpscaleCallScope> calls;
    if (m_methodFrame)
        calls.emplace(f.method, true, !hasFeature(f.render, f.card, f.quality, f.model));
    if (!calls || !calls->held()) {
        m_rule.lifted(m_step);
        return lift(cb, f, error);
    }
    if (f.method == UpscaleMethod::Fsr ? recordFsr(rhi, cb, f, edge, error) : recordDlss(cb, f, edge, error)) {
        calls.reset();                        // the fade calls nothing of the method's
        const float share = m_rule.share();
        m_rule.drew();
        return share >= 1.0f || fade(rhi, cb, f, share, error);
    }
    // The method failed or was refused: its reason stands, and the card shows the lifted scene, never a black one.
    // At rest nothing is asked for again (Lift): a failing method is not tried at every refresh.
    m_rule.lifted(UpscaleStep::Lift);
    QString unlifted;
    lift(cb, f, &unlifted);
    return false;
}

bool SceneUpscale::recordDlss(QRhiCommandBuffer *cb, const SceneUpscaleFrame &f, qint64 edge, QString *error)
{
    QRhiTexture *const images[kUpscaleViews] = { f.colour, f.depth, f.motion, f.out };
    for (int i = 0; i < kUpscaleViews; ++i) {
        if (!ensureView(i, images[i], f.objects, edge, error))
            return false;
    }

    cb->beginExternal();
    const auto *native = static_cast<const QRhiVulkanCommandBufferNativeHandles *>(cb->nativeHandles());
    if (!native || !native->commandBuffer) {
        cb->endExternal();
        *error = QStringLiteral("the upscale step found no native command buffer");
        return false;
    }
    const VkCommandBuffer vcb = native->commandBuffer;
    if (!hasFeature(f.render, f.card, f.quality, f.model)) {
        if (m_feature) {
            RawVulkanObject object;           // the frames in flight may still evaluate it
            object.device = m_device;
            object.functions = m_functions;
            object.kind = RawVulkanKind::NgxFeature;
            object.handle = quint64(reinterpret_cast<quintptr>(m_feature));
            deferRawVulkanDestroy(object, edge);
            m_feature = nullptr;
        }
        unsigned created = 0;
        m_feature = dlssCreateFeature(m_device, vcb, f.render, f.card, f.quality, f.model, &created);
        if (!m_feature) {
            cb->endExternal();
            *error = QStringLiteral("DLSS made no feature for %1 x %2 to %3 x %4 (NGX 0x%5): %6")
                         .arg(f.render.width()).arg(f.render.height()).arg(f.card.width()).arg(f.card.height())
                         .arg(created, 8, 16, QLatin1Char('0')).arg(dlssMessages().right(1500));
            refuse(f, *error);
            return false;
        }
        noteUpscaleMade();
        m_render = f.render;
        m_card = f.card;
        m_quality = f.quality;
        m_model = f.model;
        m_reset = true;
    }
    // The inputs fill their images (ABI 85, a scaled target's exact allocation); the out's content sits at its
    // allocation's bottom left: its first row is the allocation's height less its own.
    const QPoint outBase(0, f.out->pixelSize().height() - f.card.height());
    // What the evaluate is given, for its refusal: each image's allocation and format, the subrects and their bases.
    const auto facts = [&]() {
        QStringList parts;
        for (QRhiTexture *t : { f.colour, f.depth, f.motion, f.out })
            parts << QStringLiteral("%1 %2x%3 fmt %4").arg(QString::fromLatin1(t->name())).arg(t->pixelSize().width())
                         .arg(t->pixelSize().height()).arg(int(vulkanFormat(t)));
        return QStringLiteral("render %1x%2, card %3x%4 at (%5,%6), jitter (%7,%8); %9")
            .arg(f.render.width()).arg(f.render.height())
            .arg(f.card.width()).arg(f.card.height()).arg(outBase.x()).arg(outBase.y())
            .arg(f.jitter.x()).arg(f.jitter.y()).arg(parts.join(QStringLiteral("; ")));
    };
    for (QRhiTexture *t : { f.colour, f.depth, f.motion }) {
        if (t->pixelSize() != f.render) {     // DLSS goes wrong on inputs that start below their image's first row
            cb->endExternal();
            *error = QStringLiteral("the upscale step's input is not its render's size: %1").arg(facts());
            return false;
        }
    }
    if (f.out->pixelSize().width() < f.card.width() || f.out->pixelSize().height() < f.card.height()) {
        cb->endExternal();
        *error = QStringLiteral("the upscale step's out is smaller than its card: %1").arg(facts());
        return false;
    }
    // In: the inputs to shader-read and the out to general (DLSS's states), after whatever wrote them.
    const VkImageMemoryBarrier in[4] = {
        imageBarrier(f.colour, false, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL),
        imageBarrier(f.depth, true, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL),
        imageBarrier(f.motion, false, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL),
        imageBarrier(f.out, false, VK_IMAGE_LAYOUT_GENERAL),
    };
    pipelineBarrierCounted(m_functions, vcb, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0,
                           0, nullptr, 0, nullptr, 4, in);
    const auto image = [](QRhiTexture *texture, const View &view) {
        DlssImage i;
        i.image = quint64(texture->nativeTexture().object);
        i.view = view.view;
        i.format = quint32(vulkanFormat(texture));
        i.size = texture->pixelSize();
        return i;
    };
    const unsigned result = dlssEvaluate(m_device, vcb, m_feature, image(f.colour, m_views[0]),
                                         image(f.depth, m_views[1]), image(f.motion, m_views[2]),
                                         image(f.out, m_views[3]), f.render, QPoint(), outBase, f.jitter, m_reset,
                                         f.frameTimeMs);
    // Out: the out to shader-read for the passes that sample it; every access of the evaluate made visible before
    // what QRhi records next (its own barriers know nothing of the evaluate's stages).
    VkImageMemoryBarrier shown = imageBarrier(f.out, false, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL);
    shown.oldLayout = VK_IMAGE_LAYOUT_GENERAL;
    pipelineBarrierCounted(m_functions, vcb, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0,
                           0, nullptr, 0, nullptr, 1, &shown);
    cb->endExternal();
    for (QRhiTexture *t : { f.colour, f.depth, f.motion, f.out })
        t->setNativeLayout(int(VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL));
    if (result != 1) {
        *error = QStringLiteral("DLSS's evaluate failed (NGX 0x%1): %2\nNGX: %3").arg(result, 8, 16, QLatin1Char('0'))
                     .arg(facts(), dlssMessages().right(6000));
        return false;
    }
    m_reset = false;
    ++m_evaluations;
    noteUpscaleFrame(true);
    return true;
}

bool SceneUpscale::decide(QRhi *rhi, const UpscaleAsk &ask)
{
    m_methodFrame = false;
    m_drewStep = false;
    m_step = UpscaleStep::Lift;
    if (!rhi || rhi->backend() != QRhi::Vulkan || upscaleLiftOnly())
        return false;
    const auto *handles = static_cast<const QRhiVulkanNativeHandles *>(rhi->nativeHandles());
    if (!handles || !handles->dev || !handles->inst || !handles->physDev)
        return false;
    QVulkanInstance *instance = handles->inst;
    const quint64 device = quint64(reinterpret_cast<quintptr>(handles->dev));
    if (m_ruleDevice != device) {
        m_rule = UpscaleRule();
        m_ruleDevice = device;
    }
    const UpscaleHold hold
        = upscaleDeviceRequest(ask.method, quint64(reinterpret_cast<quintptr>(instance->vkInstance())),
                               quint64(reinterpret_cast<quintptr>(handles->physDev)),
                               quint64(reinterpret_cast<quintptr>(handles->dev)),
                               reinterpret_cast<void *>(instance->getInstanceProcAddr("vkGetInstanceProcAddr")),
                               reinterpret_cast<void *>(instance->getInstanceProcAddr("vkGetDeviceProcAddr")), nullptr);
    if (!m_clock.isValid())
        m_clock.start();
    m_step = m_rule.next(ask, hold, upscaleWaitReady(), m_clock.nsecsElapsed());
    m_methodFrame = m_step == UpscaleStep::Method
        && upscaleCallsIdle(ask.method, !hasFeature(ask.render, ask.card, ask.quality, ask.model));
    return m_methodFrame;
}

bool SceneUpscale::ensureFade(QRhi *rhi, const SceneUpscaleFrame &f, QString *error)
{
    if (m_fadePipeline && m_fadeScene == f.colour && m_fadeOut == f.out)
        return true;
    const QRhiShaderResourceBinding::StageFlags cs = QRhiShaderResourceBinding::ComputeStage;
    bool ok = true;
    if (!m_fadeBlock) {
        m_fadeBlock.reset(rhi->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer,
                                         quint32(sizeof(UpscaleFadeBlock))));
        m_fadeBlock->setName("srpss_upscale_fade");
        ok = m_fadeBlock->create();
    }
    if (ok && !m_fadeSampler) {
        m_fadeSampler.reset(rhi->newSampler(QRhiSampler::Linear, QRhiSampler::Linear, QRhiSampler::None,
                                            QRhiSampler::ClampToEdge, QRhiSampler::ClampToEdge));
        m_fadeSampler->setName("srpss_upscale_fade");
        ok = m_fadeSampler->create();
    }
    if (ok) {
        // The same object with other textures (its layout never changes), so the pipeline's own bindings stay valid.
        if (!m_fadeBindings) {
            m_fadeBindings.reset(rhi->newShaderResourceBindings());
            m_fadeBindings->setName("srpss_upscale_fade");
        }
        m_fadeBindings->setBindings({ QRhiShaderResourceBinding::sampledTexture(0, cs, f.colour, m_fadeSampler.get()),
                                      QRhiShaderResourceBinding::imageLoadStore(1, cs, f.out, 0),
                                      QRhiShaderResourceBinding::uniformBuffer(2, cs, m_fadeBlock.get()) });
        ok = m_fadeBindings->create();
    }
    if (ok && !m_fadePipeline) {
        const QShader shader = shaderFrom(upscale_fade_comp_qsb, upscale_fade_comp_qsb_size);
        m_fadePipeline.reset(doorComputePipeline(rhi));
        m_fadePipeline->setName("srpss_upscale_fade");
        m_fadePipeline->setShaderStage({ QRhiShaderStage::Compute, shader });
        m_fadePipeline->setShaderResourceBindings(m_fadeBindings.get());
        ok = shader.isValid() && createPipeline(m_fadePipeline.get());
    }
    if (!ok) {
        releaseFade();
        *error = QStringLiteral("the upscale step's fade (shaders/upscale_fade.comp) could not be made");
        return false;
    }
    m_fadeScene = f.colour;
    m_fadeOut = f.out;
    return true;
}

bool SceneUpscale::fade(QRhi *rhi, QRhiCommandBuffer *cb, const SceneUpscaleFrame &f, float share, QString *error)
{
    if (!ensureFade(rhi, f, error))
        return false;
    // The rows as stored: the scene fills its image, the card sits at the bottom left of the out's (lift()'s places).
    UpscaleFadeBlock block = {};
    block.rect[1] = f.out->pixelSize().height() - f.card.height();
    block.rect[2] = f.card.width();
    block.rect[3] = f.card.height();
    block.jitter[0] = float(f.shift.x() / qMax(1, f.render.width()));
    block.jitter[1] = float(f.shift.y() / qMax(1, f.render.height()));
    block.share[0] = share;
    QRhiResourceUpdateBatch *updates = rhi->nextResourceUpdateBatch();
    updateDynamicBufferCounted(updates, m_fadeBlock.get(), 0, quint32(sizeof(block)), &block);
    beginComputePassCounted(cb, updates);
    setComputePipelineAdopting(cb, m_fadePipeline.get());
    cb->setShaderResources();
    dispatchCounted(cb, (f.card.width() + 7) / 8, (f.card.height() + 7) / 8, 1);
    endComputePassCounted(cb);
    return true;
}

bool SceneUpscale::lift(QRhiCommandBuffer *cb, const SceneUpscaleFrame &f, QString *error)
{
    // The content sits at each allocation's bottom left (rows from the image's first): the same bases the evaluate uses.
    const QSize held = f.colour->pixelSize();
    const QSize shown = f.out->pixelSize();
    if (held.width() < f.render.width() || held.height() < f.render.height() || shown.width() < f.card.width()
        || shown.height() < f.card.height()) {
        *error = QStringLiteral("the upscale step's lift: the scene %1x%2 holds no %3x%4, or the card %5x%6 no %7x%8")
                     .arg(held.width()).arg(held.height()).arg(f.render.width()).arg(f.render.height())
                     .arg(shown.width()).arg(shown.height()).arg(f.card.width()).arg(f.card.height());
        return false;
    }
    cb->beginExternal();
    const auto *native = static_cast<const QRhiVulkanCommandBufferNativeHandles *>(cb->nativeHandles());
    if (!native || !native->commandBuffer) {
        cb->endExternal();
        *error = QStringLiteral("the upscale step found no native command buffer");
        return false;
    }
    const VkCommandBuffer vcb = native->commandBuffer;
    const VkImageMemoryBarrier in[2] = {
        imageBarrier(f.colour, false, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL),
        imageBarrier(f.out, false, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL),
    };
    pipelineBarrierCounted(m_functions, vcb, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0,
                           0, nullptr, 0, nullptr, 2, in);
    VkImageBlit region = {};
    region.srcSubresource.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
    region.srcSubresource.layerCount = 1;
    region.srcOffsets[0] = { 0, held.height() - f.render.height(), 0 };
    region.srcOffsets[1] = { f.render.width(), held.height(), 1 };
    region.dstSubresource.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
    region.dstSubresource.layerCount = 1;
    region.dstOffsets[0] = { 0, shown.height() - f.card.height(), 0 };
    region.dstOffsets[1] = { f.card.width(), shown.height(), 1 };
    blitImageCounted(m_functions, vcb, reinterpret_cast<VkImage>(quintptr(f.colour->nativeTexture().object)),
                     VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                     reinterpret_cast<VkImage>(quintptr(f.out->nativeTexture().object)),
                     VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &region, VK_FILTER_LINEAR);
    VkImageMemoryBarrier back[2] = {
        imageBarrier(f.colour, false, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL),
        imageBarrier(f.out, false, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL),
    };
    back[0].oldLayout = VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL;
    back[1].oldLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
    pipelineBarrierCounted(m_functions, vcb, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0,
                           0, nullptr, 0, nullptr, 2, back);
    cb->endExternal();
    f.colour->setNativeLayout(int(VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL));
    f.out->setNativeLayout(int(VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL));
    m_reset = true;                       // DLSS's history starts at its first evaluate
    ++m_lifted;
    noteUpscaleFrame(false);
    return true;
}

bool SceneUpscale::ensureScratch(QRhi *rhi, const QSize &size, QString *error)
{
    if (m_scratch && m_scratch->pixelSize() == size)
        return true;
    // The old one retired (deleteLater): after the frames in flight.
    // UsedAsTransferSource: the step copies it into the program's out (Vulkan wants the usage said when it is made).
    m_scratch.reset(rhi->newTexture(QRhiTexture::RGBA16F, size, 1,
                                    QRhiTexture::UsedWithLoadStore | QRhiTexture::UsedAsTransferSource));
    m_scratch->setName("srpss_fsr_out");
    if (!m_scratch->create()) {
        m_scratch.reset();
        *error = QStringLiteral("FSR's scratch image (%1 x %2) could not be made").arg(size.width()).arg(size.height());
        return false;
    }
    return true;
}

bool SceneUpscale::recordFsr(QRhi *rhi, QRhiCommandBuffer *cb, const SceneUpscaleFrame &f, qint64 edge, QString *error)
{
    if (!f.cameraKnown) {
        *error = QStringLiteral("FSR has no camera this frame (the step's projection gave no near, far and field)");
        return false;
    }
    const auto *handles = static_cast<const QRhiVulkanNativeHandles *>(rhi->nativeHandles());
    QVulkanInstance *instance = handles->inst;
    const QSize held = f.colour->pixelSize();
    const QSize shown = f.out->pixelSize();
    if (held != f.render || f.depth->pixelSize() != f.render || f.motion->pixelSize() != f.render
        || shown.width() < f.card.width() || shown.height() < f.card.height()) {
        *error = QStringLiteral("FSR: the scene %1x%2 (its motion %3x%4) is not %5x%6, or the card %7x%8 holds no %9x%10")
                     .arg(held.width()).arg(held.height()).arg(f.motion->pixelSize().width())
                     .arg(f.motion->pixelSize().height()).arg(f.render.width()).arg(f.render.height())
                     .arg(shown.width()).arg(shown.height()).arg(f.card.width()).arg(f.card.height());
        return false;
    }
    // The inputs fill their images (ABI 85). The out's content sits at its allocation's bottom left and FFX writes from
    // the first row, so a base there copies.
    const QPoint outBase(0, shown.height() - f.card.height());
    const bool copyOut = !outBase.isNull();
    if (copyOut && !ensureScratch(rhi, f.card, error))
        return false;
    // The context at the inputs' and the out's sizes as read (a card within its allocation needs no new one).
    const QSize maxRender = f.render;
    const QSize maxOut = copyOut ? f.card : shown;
    if (!m_fsr || m_fsrMaxRender != maxRender || m_fsrMaxOut != maxOut) {
        if (m_fsr) {
            RawVulkanObject object;           // the frames in flight may still dispatch it
            object.device = m_device;
            object.functions = m_functions;
            object.kind = RawVulkanKind::FfxContext;
            object.handle = quint64(reinterpret_cast<quintptr>(m_fsr));
            deferRawVulkanDestroy(object, edge);
            m_fsr = nullptr;
        }
        QString why;
        m_fsr = fsrCreateContext(quint64(reinterpret_cast<quintptr>(handles->physDev)), m_device,
                                 reinterpret_cast<void *>(instance->getInstanceProcAddr("vkGetDeviceProcAddr")),
                                 maxRender, maxOut, &why);
        if (!m_fsr) {
            *error = QStringLiteral("FSR: %1").arg(why);
            refuse(f, *error);
            return false;
        }
        noteUpscaleMade();
        m_fsrMaxRender = maxRender;
        m_fsrMaxOut = maxOut;
        m_reset = true;
    }
    if (m_render != f.render || m_card != f.card) {
        m_render = f.render;
        m_card = f.card;
        m_reset = true;
    }
    QRhiTexture *out = copyOut ? m_scratch.get() : f.out;

    cb->beginExternal();
    const auto *native = static_cast<const QRhiVulkanCommandBufferNativeHandles *>(cb->nativeHandles());
    if (!native || !native->commandBuffer) {
        cb->endExternal();
        *error = QStringLiteral("the upscale step found no native command buffer");
        return false;
    }
    const VkCommandBuffer vcb = native->commandBuffer;
    // Each texture to its layout from the one QRhi or this step last left it in (the tracking follows).
    const auto transition = [&](std::initializer_list<std::pair<QRhiTexture *, VkImageLayout>> list) {
        VkImageMemoryBarrier barriers[8];
        uint32_t count = 0;
        for (const auto &entry : list)
            barriers[count++] = imageBarrier(entry.first, entry.first->format() == QRhiTexture::D32F, entry.second);
        pipelineBarrierCounted(m_functions, vcb, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT,
                               0, 0, nullptr, 0, nullptr, count, barriers);
        for (const auto &entry : list)
            entry.first->setNativeLayout(int(entry.second));
    };
    const auto copy = [&](QRhiTexture *from, const QPoint &fromAt, QRhiTexture *to, const QPoint &toAt,
                          const QSize &size) {
        const VkImageAspectFlags aspect = from->format() == QRhiTexture::D32F ? VK_IMAGE_ASPECT_DEPTH_BIT
                                                                             : VK_IMAGE_ASPECT_COLOR_BIT;
        VkImageCopy region = {};
        region.srcSubresource.aspectMask = aspect;
        region.srcSubresource.layerCount = 1;
        region.srcOffset = { fromAt.x(), fromAt.y(), 0 };
        region.dstSubresource.aspectMask = aspect;
        region.dstSubresource.layerCount = 1;
        region.dstOffset = { toAt.x(), toAt.y(), 0 };
        region.extent = { uint32_t(size.width()), uint32_t(size.height()), 1 };
        copyImageCounted(m_functions, vcb, reinterpret_cast<VkImage>(quintptr(from->nativeTexture().object)),
                         VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                         reinterpret_cast<VkImage>(quintptr(to->nativeTexture().object)),
                         VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &region);
    };
    // FSR's states: the inputs shader-read, the out general (FFX hands them back in those).
    transition({ { f.colour, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL },
                 { f.depth, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL },
                 { f.motion, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL }, { out, VK_IMAGE_LAYOUT_GENERAL } });
    const auto image = [](QRhiTexture *texture, bool isDepth) {
        FsrImage i;
        i.image = quint64(texture->nativeTexture().object);
        i.size = texture->pixelSize();
        i.depth = isDepth;
        return i;
    };
    FsrFrame frame;
    frame.colour = image(f.colour, false);
    frame.depth = image(f.depth, true);
    frame.motion = image(f.motion, false);
    frame.out = image(out, false);
    frame.render = f.render;
    frame.card = f.card;
    frame.jitter = f.jitter;
    frame.reset = m_reset;
    frame.frameTimeMs = f.frameTimeMs;
    frame.cameraNear = f.cameraNear;
    frame.cameraFar = f.cameraFar;
    frame.fovY = f.fovY;
    const int result = fsrDispatch(m_fsr, vcb, frame);
    if (copyOut) {
        transition({ { out, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL }, { f.out, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL } });
        copy(out, QPoint(), f.out, outBase, f.card);
    }
    // Out: shader-read for the passes that sample it; every access made visible before what QRhi records next.
    transition({ { f.out, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL } });
    cb->endExternal();
    if (result != 0) {
        *error = QStringLiteral("FSR's dispatch failed (FFX %1): render %2x%3, card %4x%5 at (%6,%7)")
                     .arg(result).arg(f.render.width()).arg(f.render.height())
                     .arg(f.card.width()).arg(f.card.height()).arg(outBase.x()).arg(outBase.y());
        return false;
    }
    m_reset = false;
    ++m_evaluations;
    noteUpscaleFrame(true);
    return true;
}

} // namespace srpss_core
