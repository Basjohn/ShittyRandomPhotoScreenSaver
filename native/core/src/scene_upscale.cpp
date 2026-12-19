#include "scene_upscale.h"

#include "upscalers.h"
#include "vulkan_context.h" // the views' and features' deferred release

#include <rhi/qrhi.h>
#include <rhi/qrhi_platform.h>

#include <QtGui/QVulkanFunctions>
#include <QtGui/QVulkanInstance>

#include <vulkan/vulkan.h>

#include <optional>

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
    // P3: the frame decide() chose: DLSS only where NGX is ready on the device and its lock is free now (taken since
    // by another thread: this frame is lifted, its jitter half a render pixel at most, DLSS's history restarting).
    std::optional<DlssCallScope> calls;
    if (m_dlssFrame)
        calls.emplace(true);
    if (!calls || !calls->held())
        return lift(cb, f, error);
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

bool SceneUpscale::decide(QRhi *rhi)
{
    m_dlssFrame = false;
    if (!rhi || rhi->backend() != QRhi::Vulkan || upscaleLiftOnly())
        return false;
    const auto *handles = static_cast<const QRhiVulkanNativeHandles *>(rhi->nativeHandles());
    if (!handles || !handles->dev || !handles->inst || !handles->physDev)
        return false;
    QVulkanInstance *instance = handles->inst;
    const DlssHold hold
        = dlssDeviceRequest(quint64(reinterpret_cast<quintptr>(instance->vkInstance())),
                            quint64(reinterpret_cast<quintptr>(handles->physDev)),
                            quint64(reinterpret_cast<quintptr>(handles->dev)),
                            reinterpret_cast<void *>(instance->getInstanceProcAddr("vkGetInstanceProcAddr")),
                            reinterpret_cast<void *>(instance->getInstanceProcAddr("vkGetDeviceProcAddr")), nullptr);
    m_dlssFrame = hold == DlssHold::Ready && dlssCallsIdle();
    return m_dlssFrame;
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

} // namespace srpss_core
