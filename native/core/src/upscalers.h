// The upscalers (19 Dec 2026; Docs/Guides/Upscalers_DLSS_FSR.md): NVIDIA DLSS through NGX (built in with
// SRPSS_HAS_DLSS, from the pinned SDK tag v310.9.16) and AMD FSR through the FFX API (SRPSS_HAS_FSR, the pinned FSR SDK
// tag v2.4.0; its loader is loaded at runtime from the module's folder, never linked), each on the core's own Vulkan
// device (vulkan_context.h). Stage 1: the extensions each asks for at instance and device creation, and each one's
// availability on a device (upscalerFacts); the evaluate and its cost follow (stage 2). A core built without either
// reports it unavailable, and its instance and devices are created exactly as before.
#pragma once

#include <QtCore/QByteArrayList>
#include <QtCore/QJsonObject>
#include <QtCore/QPoint>
#include <QtCore/QPointF>
#include <QtCore/QSize>
#include <QtCore/QString>

namespace srpss_core {

// Before the process instance is created: the instance extensions NGX asks for (empty without DLSS). The caller enables
// those the loader offers; an absent one only leaves DLSS unavailable.
QByteArrayList upscalerInstanceExtensions();

// Before a device is created on (instance, physical device): the device extensions NGX asks for (empty without DLSS).
// `getInstanceProcAddr` is the loader's (the core links no Vulkan library). The caller enables those the device offers.
QByteArrayList upscalerDeviceExtensions(quint64 instance, quint64 physicalDevice, void *getInstanceProcAddr);

// {"dlss": {...}, "fsr": {...}}: each one built in or not, and on this device its availability and why not. DLSS: NGX
// initialised on the device for the query and shut down again; FSR: its loader loaded from `moduleDir`, the Vulkan
// upscaler's versions queried, the loader released. GUI thread, between frames (no command buffer is used).
QJsonObject upscalerFacts(quint64 instance, quint64 physicalDevice, quint64 device, void *getInstanceProcAddr,
                          void *getDeviceProcAddr, const QString &moduleDir);

// A harness's GPU bench (19 Dec; Docs/Guides/Upscalers_DLSS_FSR.md stage 2): each built-in upscaler at each quality
// mode, upscaling synthetic inputs (colour RGBA16F, depth R32F, motion RG16F at the method's render size) to an
// RGBA16F output of outWidth x outHeight; per mode the render size, the creation's CPU time and the evaluate's GPU
// time over `frames` evaluations, one at a time (median, p90, min after a warm-up). Its own command pool, fence and
// timestamps on (family, queueIndex) of the device: the caller keeps that queue idle meanwhile (a hidden host that
// draws nothing). DLSS's NGX is initialised for the run and shut down after it.
QJsonObject upscalerBenchmark(quint64 instance, quint64 physicalDevice, quint64 device, void *getInstanceProcAddr,
                              void *getDeviceProcAddr, quint32 family, quint32 queueIndex, int outWidth,
                              int outHeight, int frames);

// P2.1 (19 Dec, ABI 70; the guide's "DLSS in the frame"): DLSS Super Resolution at Quality inside a frame of a device
// the core made. NGX is initialised on the device at its first upscale step (dlssDeviceHold, render thread) and held
// until the device's teardown (dlssDeviceRelease: its queues idle, the deferred objects released, before
// vkDestroyDevice). False with the reason where DLSS is not built in, the bridge is absent or NGX refuses the device.
bool dlssDeviceHold(quint64 instance, quint64 physicalDevice, quint64 device, void *getInstanceProcAddr,
                    void *getDeviceProcAddr, QString *why);
bool dlssDeviceRelease(quint64 device); // true when NGX was held on it
// A feature from `render` to `out` (HDR colour, low-resolution motion, auto-exposure), recorded into `commandBuffer`
// (a VkCommandBuffer of the frame); null with the NGX result. Released by dlssReleaseFeature once no frame in flight
// uses it (vulkan_context.h deferRawVulkanDestroy, RawVulkanKind::NgxFeature).
void *dlssCreateFeature(quint64 device, void *commandBuffer, const QSize &render, const QSize &out, unsigned *result);
void dlssReleaseFeature(void *feature);
// NGX's last messages (warnings and errors), one a line, for a refusal's reason; empty without DLSS.
QString dlssMessages();
// An image DLSS reads (in VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL) or writes (the out, VK_IMAGE_LAYOUT_GENERAL).
struct DlssImage
{
    quint64 image = 0;   // VkImage
    quint64 view = 0;    // VkImageView
    quint32 format = 0;  // VkFormat
    QSize size;          // the image's pixels (its allocation)
};
// The evaluate, recorded into `commandBuffer`: the inputs' content of `render` pixels at `inputBase` (colour, depth and
// motion share one layout), the out's at `outBase`, both in rows from each image's first; `jitter` in render pixels.
// The NGX result (1: success).
unsigned dlssEvaluate(quint64 device, void *commandBuffer, void *feature, const DlssImage &colour,
                      const DlssImage &depth, const DlssImage &motion, const DlssImage &out, const DlssImage *bias,
                      const QSize &render,
                      const QPoint &inputBase, const QPoint &outBase, const QPointF &jitter, bool reset,
                      float frameTimeMs);
} // namespace srpss_core
