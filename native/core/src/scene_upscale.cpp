#include "scene_upscale.h"

#include "upscalers.h"
#include "vulkan_context.h" // the views' and features' deferred release

#include <rhi/qrhi.h>
#include <rhi/qrhi_platform.h>

#include <QtGui/QVulkanFunctions>
#include <QtGui/QVulkanInstance>

#include <vulkan/vulkan.h>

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

} // namespace

SceneUpscale::~SceneUpscale()
{
    for (std::unique_ptr<QRhiTexture> &scratch : m_scratch)
        scratch.reset();                      // as the content's own targets go (QRhi defers their images)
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
    for (std::unique_ptr<QRhiTexture> &scratch : m_scratch) {
        if (scratch)
            scratch.release()->deleteLater();  // QRhi releases it after the frames in flight
    }
    m_render = QSize();
    m_card = QSize();
    m_reset = true;
}

bool SceneUpscale::ensureView(View &view, QRhiTexture *texture, bool depth, qint64 edge, QString *error)
{
    const quint64 image = quint64(texture->nativeTexture().object);
    if (view.view && view.image == image)
        return true;
    retireView(view, edge); // the target was made again (a resize): its old image's view goes with the frames using it
    VkImageViewCreateInfo info = {};
    info.sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO;
    info.image = reinterpret_cast<VkImage>(quintptr(image));
    info.viewType = VK_IMAGE_VIEW_TYPE_2D;
    info.format = vulkanFormat(texture);
    info.subresourceRange.aspectMask = depth ? VK_IMAGE_ASPECT_DEPTH_BIT : VK_IMAGE_ASPECT_COLOR_BIT;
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
    if (m_device != device) {
        release(edge);                        // another device (after a loss): nothing of the old one is reused
        m_device = device;
        m_functions = instance->deviceFunctions(handles->dev);
    }
    if (!m_functions) {
        *error = QStringLiteral("the upscale step found no device functions");
        return false;
    }
    if (f.method != m_method) {               // ABI 79: another method (a program change): nothing of the old one is reused
        release(edge);
        m_method = f.method;
    }
    // P3: the frame decide() chose: the method only where it is ready on the device and its lock is free now (taken
    // since by another thread: this frame is lifted, its jitter half a render pixel at most, the history restarting).
    std::optional<UpscaleCallScope> calls;
    if (m_methodFrame)
        calls.emplace(f.method, true);
    if (!calls || !calls->held())
        return lift(cb, f, error);
    if (f.method == UpscaleMethod::Fsr)
        return recordFsr(rhi, cb, f, edge, error);
    if (!ensureView(m_views[0], f.colour, false, edge, error) || !ensureView(m_views[1], f.depth, true, edge, error)
        || !ensureView(m_views[2], f.motion, false, edge, error) || !ensureView(m_views[3], f.out, false, edge, error))
        return false;

    cb->beginExternal();
    const auto *native = static_cast<const QRhiVulkanCommandBufferNativeHandles *>(cb->nativeHandles());
    if (!native || !native->commandBuffer) {
        cb->endExternal();
        *error = QStringLiteral("the upscale step found no native command buffer");
        return false;
    }
    const VkCommandBuffer vcb = native->commandBuffer;
    if (!m_feature || m_render != f.render || m_card != f.card || m_quality != f.quality) {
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
        m_feature = dlssCreateFeature(device, vcb, f.render, f.card, f.quality, &created);
        if (!m_feature) {
            cb->endExternal();
            *error = QStringLiteral("DLSS made no feature for %1 x %2 to %3 x %4 (NGX 0x%5): %6")
                         .arg(f.render.width()).arg(f.render.height()).arg(f.card.width()).arg(f.card.height())
                         .arg(created, 8, 16, QLatin1Char('0')).arg(dlssMessages().right(1500));
            return false;
        }
        m_render = f.render;
        m_card = f.card;
        m_quality = f.quality;
        m_reset = true;
    }
    // The content sits at each allocation's bottom left: its first row is the allocation's height less its own.
    const QPoint inputBase(0, f.colour->pixelSize().height() - f.render.height());
    const QPoint outBase(0, f.out->pixelSize().height() - f.card.height());
    // What the evaluate is given, for its refusal: each image's allocation and format, the subrects and their bases.
    const auto facts = [&]() {
        QStringList parts;
        for (QRhiTexture *t : { f.colour, f.depth, f.motion, f.out })
            parts << QStringLiteral("%1 %2x%3 fmt %4").arg(QString::fromLatin1(t->name())).arg(t->pixelSize().width())
                         .arg(t->pixelSize().height()).arg(int(vulkanFormat(t)));
        return QStringLiteral("render %1x%2 at (%3,%4), card %5x%6 at (%7,%8), jitter (%9,%10); %11")
            .arg(f.render.width()).arg(f.render.height()).arg(inputBase.x()).arg(inputBase.y())
            .arg(f.card.width()).arg(f.card.height()).arg(outBase.x()).arg(outBase.y())
            .arg(f.jitter.x()).arg(f.jitter.y()).arg(parts.join(QStringLiteral("; ")));
    };
    for (QRhiTexture *t : { f.colour, f.depth, f.motion }) {
        if (t->pixelSize().width() < f.render.width() || t->pixelSize().height() < f.render.height()) {
            cb->endExternal();
            *error = QStringLiteral("the upscale step's input is smaller than its render: %1").arg(facts());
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
    m_functions->vkCmdPipelineBarrier(vcb, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0,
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
                                         image(f.out, m_views[3]), f.render, inputBase, outBase, f.jitter, m_reset,
                                         f.frameTimeMs);
    // Out: the out to shader-read for the passes that sample it; every access of the evaluate made visible before
    // what QRhi records next (its own barriers know nothing of the evaluate's stages).
    VkImageMemoryBarrier shown = imageBarrier(f.out, false, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL);
    shown.oldLayout = VK_IMAGE_LAYOUT_GENERAL;
    m_functions->vkCmdPipelineBarrier(vcb, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0,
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

bool SceneUpscale::decide(QRhi *rhi, UpscaleMethod method)
{
    m_methodFrame = false;
    if (!rhi || rhi->backend() != QRhi::Vulkan || upscaleLiftOnly())
        return false;
    const auto *handles = static_cast<const QRhiVulkanNativeHandles *>(rhi->nativeHandles());
    if (!handles || !handles->dev || !handles->inst || !handles->physDev)
        return false;
    QVulkanInstance *instance = handles->inst;
    const UpscaleHold hold
        = upscaleDeviceRequest(method, quint64(reinterpret_cast<quintptr>(instance->vkInstance())),
                               quint64(reinterpret_cast<quintptr>(handles->physDev)),
                               quint64(reinterpret_cast<quintptr>(handles->dev)),
                               reinterpret_cast<void *>(instance->getInstanceProcAddr("vkGetInstanceProcAddr")),
                               reinterpret_cast<void *>(instance->getInstanceProcAddr("vkGetDeviceProcAddr")), nullptr);
    m_methodFrame = hold == UpscaleHold::Ready && upscaleCallsIdle(method);
    return m_methodFrame;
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
    m_functions->vkCmdPipelineBarrier(vcb, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0,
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
    m_functions->vkCmdBlitImage(vcb, reinterpret_cast<VkImage>(quintptr(f.colour->nativeTexture().object)),
                                VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                                reinterpret_cast<VkImage>(quintptr(f.out->nativeTexture().object)),
                                VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &region, VK_FILTER_LINEAR);
    VkImageMemoryBarrier back[2] = {
        imageBarrier(f.colour, false, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL),
        imageBarrier(f.out, false, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL),
    };
    back[0].oldLayout = VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL;
    back[1].oldLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
    m_functions->vkCmdPipelineBarrier(vcb, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0,
                                      0, nullptr, 0, nullptr, 2, back);
    cb->endExternal();
    f.colour->setNativeLayout(int(VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL));
    f.out->setNativeLayout(int(VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL));
    m_reset = true;                       // DLSS's history starts at its first evaluate
    ++m_lifted;
    noteUpscaleFrame(false);
    return true;
}

bool SceneUpscale::ensureScratch(QRhi *rhi, int index, const QSize &size, QString *error)
{
    std::unique_ptr<QRhiTexture> &scratch = m_scratch[index];
    if (scratch && scratch->pixelSize() == size)
        return true;
    if (scratch)
        scratch.release()->deleteLater();    // after the frames in flight
    const bool depth = index == 1;
    const QRhiTexture::Format format = depth ? QRhiTexture::D32F : QRhiTexture::RGBA16F;
    const QRhiTexture::Flags flags = depth ? QRhiTexture::Flags(QRhiTexture::RenderTarget)
                                     : index == 3 ? QRhiTexture::Flags(QRhiTexture::UsedWithLoadStore)
                                                  : QRhiTexture::Flags();
    scratch.reset(rhi->newTexture(format, size, 1, flags));
    static const char *const names[4] = { "srpss_fsr_colour", "srpss_fsr_depth", "srpss_fsr_motion", "srpss_fsr_out" };
    scratch->setName(names[index]);
    if (!scratch->create()) {
        scratch.reset();
        *error = QStringLiteral("FSR's scratch image %1 (%2 x %3) could not be made")
                     .arg(QLatin1String(names[index])).arg(size.width()).arg(size.height());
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
    if (f.depth->pixelSize() != held || f.motion->pixelSize().width() < f.render.width()
        || f.motion->pixelSize().height() < f.render.height() || held.width() < f.render.width()
        || held.height() < f.render.height() || shown.width() < f.card.width() || shown.height() < f.card.height()) {
        *error = QStringLiteral("FSR: the scene %1x%2 (its motion %3x%4) holds no %5x%6, or the card %7x%8 no %9x%10")
                     .arg(held.width()).arg(held.height()).arg(f.motion->pixelSize().width())
                     .arg(f.motion->pixelSize().height()).arg(f.render.width()).arg(f.render.height())
                     .arg(shown.width()).arg(shown.height()).arg(f.card.width()).arg(f.card.height());
        return false;
    }
    // The content sits at each allocation's bottom left; FFX reads and writes from the first row, so a base copies.
    const QPoint inputBase(0, held.height() - f.render.height());
    const QPoint motionBase(0, f.motion->pixelSize().height() - f.render.height());
    const QPoint outBase(0, shown.height() - f.card.height());
    const bool copyIn = !inputBase.isNull() || !motionBase.isNull();
    const bool copyOut = !outBase.isNull();
    if ((copyIn && (!ensureScratch(rhi, 0, f.render, error) || !ensureScratch(rhi, 1, f.render, error)
                    || !ensureScratch(rhi, 2, f.render, error)))
        || (copyOut && !ensureScratch(rhi, 3, f.card, error)))
        return false;
    // The context at the inputs' and the out's sizes as read (a content within them needs no new one).
    const QSize maxRender = copyIn ? f.render : held;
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
            return false;
        }
        m_fsrMaxRender = maxRender;
        m_fsrMaxOut = maxOut;
        m_reset = true;
    }
    if (m_render != f.render || m_card != f.card) {
        m_render = f.render;
        m_card = f.card;
        m_reset = true;
    }
    QRhiTexture *colour = copyIn ? m_scratch[0].get() : f.colour;
    QRhiTexture *depth = copyIn ? m_scratch[1].get() : f.depth;
    QRhiTexture *motion = copyIn ? m_scratch[2].get() : f.motion;
    QRhiTexture *out = copyOut ? m_scratch[3].get() : f.out;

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
        m_functions->vkCmdPipelineBarrier(vcb, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT,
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
        m_functions->vkCmdCopyImage(vcb, reinterpret_cast<VkImage>(quintptr(from->nativeTexture().object)),
                                    VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                                    reinterpret_cast<VkImage>(quintptr(to->nativeTexture().object)),
                                    VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &region);
    };
    if (copyIn) {
        transition({ { f.colour, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL }, { f.depth, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL },
                     { f.motion, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL }, { colour, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL },
                     { depth, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL }, { motion, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL } });
        copy(f.colour, inputBase, colour, QPoint(), f.render);
        copy(f.depth, inputBase, depth, QPoint(), f.render);
        copy(f.motion, motionBase, motion, QPoint(), f.render);
        transition({ { f.colour, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL },
                     { f.depth, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL },
                     { f.motion, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL } });
    }
    // FSR's states: the inputs shader-read, the out general (FFX hands them back in those).
    transition({ { colour, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL }, { depth, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL },
                 { motion, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL }, { out, VK_IMAGE_LAYOUT_GENERAL } });
    const auto image = [](QRhiTexture *texture, bool isDepth) {
        FsrImage i;
        i.image = quint64(texture->nativeTexture().object);
        i.size = texture->pixelSize();
        i.depth = isDepth;
        return i;
    };
    FsrFrame frame;
    frame.colour = image(colour, false);
    frame.depth = image(depth, true);
    frame.motion = image(motion, false);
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
        *error = QStringLiteral("FSR's dispatch failed (FFX %1): render %2x%3 at (%4,%5), card %6x%7 at (%8,%9)")
                     .arg(result).arg(f.render.width()).arg(f.render.height()).arg(inputBase.x()).arg(inputBase.y())
                     .arg(f.card.width()).arg(f.card.height()).arg(outBase.x()).arg(outBase.y());
        return false;
    }
    m_reset = false;
    ++m_evaluations;
    noteUpscaleFrame(true);
    return true;
}

} // namespace srpss_core
