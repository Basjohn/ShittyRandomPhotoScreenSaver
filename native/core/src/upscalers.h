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

// Before a device is created on (instance, physical device): the device extensions NGX asks for (empty without DLSS, and on
// a card that is not NVIDIA's). The caller enables those the device offers and tells which it has not
// (upscaleDeviceKnown). NGX loads itself to answer: about 0.6 s on the RTX 4090, and about 0.4 s again after its
// requirements were asked (the probe below). The answer never changes for a physical device, so it is asked once, on a
// thread of its own from the instance's creation (upscalerAskDevice), and kept until the instance goes
// (upscalerForgetDevices, before vkDestroyInstance: a question still running ends first). A device wanted before the
// answer waits for the rest of it: without these extensions it would have no DLSS for its life.
void upscalerAskDevice(quint64 instance, quint64 physicalDevice, quint32 vendorId);
QByteArrayList upscalerDeviceExtensions(quint64 instance, quint64 physicalDevice, quint32 vendorId);
void upscalerForgetDevices();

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
                              int outHeight, int frames, int dlssModel = 0); // ABI 97: the model of DLSS's runs

// P4 (19 Dec, ABI 79): the upscale step's methods. DLSS (NGX) and FSR (FFX's Vulkan upscaler).
enum class UpscaleMethod { Dlss = 0, Fsr = 1 };
constexpr int kUpscaleMethodCount = 2;
QLatin1String upscaleMethodName(UpscaleMethod method); // "dlss", "fsr"

// P3 (ABI 74): NGX is not thread safe (the SDK guide 5.2.4), so every NGX call runs under one process lock; P4: FFX's
// calls under one of their own. The render thread only tries it (tryOnly) and lifts a frame it could not take; every
// other caller waits. ABI 94: whoever waits for NGX's turn holds the driver's too (UpscaleDriverScope, taken first), and
// a frame that `makes` a feature tries both.
class UpscaleCallScope
{
public:
    UpscaleCallScope(UpscaleMethod method, bool tryOnly, bool makes = false);
    ~UpscaleCallScope();
    UpscaleCallScope(const UpscaleCallScope &) = delete;
    UpscaleCallScope &operator=(const UpscaleCallScope &) = delete;
    bool held() const { return m_held; }

private:
    UpscaleMethod m_method;
    bool m_driver = false;
    bool m_held = false;
};

// ABI 94: a device made or ended (vulkan_context.cpp) and NGX's start, questions, features and end are never under way
// at once. NVIDIA's driver holds the lock of its Vulkan part and wants the one of its CUDA part where a device is made,
// and the other way round where NGX starts on one: on 26 Dec each waited for the other for good. NGX's own lock is not
// this one, because a frame's evaluate holds that: a device takes about 0.13 s, and the picture DLSS draws on another
// display would be the plainly enlarged scene for as long. Taken before NGX's lock, or tried; held over one call.
class UpscaleDriverScope
{
public:
    UpscaleDriverScope();
    ~UpscaleDriverScope();
    UpscaleDriverScope(const UpscaleDriverScope &) = delete;
    UpscaleDriverScope &operator=(const UpscaleDriverScope &) = delete;
};

// P2.1 (ABI 70), P3 (ABI 74), P4 (ABI 79): a method on a device the core made, held per (device, method). Its
// initialisation runs on a thread of its own from the device's first request, never on a frame path: DLSS's NGX
// initialisation (about 2 s on the RTX 4090); FSR's warm context (FFX's runtime loads on its first context, about 0.9
// s, later ones about 13 ms). Pending until it ends, then Ready or Failed (with its reason, for the device's life). Each
// device the core makes is known here from its creation (upscaleDeviceKnown, vulkan_context.cpp) to its release
// (upscaleDeviceRelease: its queues idle and the deferred objects released, before vkDestroyDevice; a running
// initialisation and probe end first), and a method starts on every known device together: at the first request (a
// step's), at upscalePrepare (Python, when a mode draws with it: the first switch finds it ready), or at a device's
// creation while the method is in use or wanted (a device replaced after a loss).
// ABI 94: no window waits for a method. NGX's first call takes about two seconds, and a device made meanwhile waits for
// it, so neither a start nor the probe begins before the GUI thread is back in its event loop: a start makes its windows
// one after the other in one turn of it, and the core learns of a window by giving it its device, so nothing else says
// that one is still to come. A window whose frame asks for the method is past that (a harness without an event loop).
enum class UpscaleHold { Pending, Ready, Failed };
// `lacks`: the extensions NGX asked for and the driver has not. NGX judges the card alone and would say yes, and then
// refuse every feature: with one missing, DLSS's start fails and its availability is no, both with the names (ABI 95).
void upscaleDeviceKnown(quint64 instance, quint64 physicalDevice, quint64 device, void *getInstanceProcAddr,
                        void *getDeviceProcAddr, quint32 vendorId, const QByteArrayList &lacks);
void upscalePrepare(UpscaleMethod method);
// ABI 76, 79: each method's availability on a physical device, asked on a thread of its own from the first device the
// core makes on it and kept for the process: DLSS's NGX requirements (no initialisation; not NVIDIA: unavailable with no
// NGX call), FSR's Vulkan upscaler among FFX's versions. {"dlss": {"available", "why"}, "fsr": {...}}, each with
// "pending": true from the device's creation until the answer comes. ABI 91: an entry of its own
// (upscale_availability), of the card and not of a host, so it answers after every window has gone; Python's graphics
// abilities ``dlss`` and ``fsr`` read it.
QJsonObject upscaleAvailability(quint64 physicalDevice);
UpscaleHold upscaleDeviceRequest(UpscaleMethod method, quint64 instance, quint64 physicalDevice, quint64 device,
                                 void *getInstanceProcAddr, void *getDeviceProcAddr, QString *why);
UpscaleHold upscaleDeviceState(UpscaleMethod method, quint64 device, QString *why = nullptr); // never asked: Pending
bool upscaleDeviceRelease(quint64 device);                     // true when NGX was held on it (shut down here)
// Whether a frame's UpscaleCallScope would be held now (a probe; the frame's decision, SceneUpscale::decide).
bool upscaleCallsIdle(UpscaleMethod method, bool makes);
// The harness controls (stage_control): upscale_wait_ready (a request waits for the initialisation: a take's frames
// are DLSS's from its first, as before ABI 74) and upscale_lift_only (DLSS treated as unavailable: the lift's proof).
// ABI 89: upscale_refuse_feature (no feature and no context is made: the refusal's proof).
void setUpscaleWaitReady(bool wait);
bool upscaleWaitReady();
void setUpscaleLiftOnly(bool lift);
bool upscaleLiftOnly();
void setUpscaleRefuseFeature(bool refuse);
// The upscale steps' frames, process-wide (lifted: no DLSS that frame; evaluated) and every device's hold. ABI 89: the
// features and contexts made, and the refusals (the last kUpscaleRefusalsKept with their sizes and reason).
void noteUpscaleFrame(bool evaluated);
// `asked`: DLSS's model as its feature was asked for (kDlssModelDefault: the library's own choice), `runs`: the letter the
// library says it runs, both kept for upscale_state()'s "dlss_model" (ABI 97). FSR's context has neither.
void noteUpscaleMade();
void noteDlssModel(int asked, char runs);
// ABI 91: a view of DLSS's made (colour, depth, motion, out): the targets' generation it is of, and whether its image
// has the number of the one its last view was of (a target made again, or one that stood while another was).
constexpr int kUpscaleViews = 4;
void noteUpscaleView(int index, quint64 objects, bool sameImage);
constexpr int kUpscaleRefusalsKept = 8;
void noteUpscaleRefusal(UpscaleMethod method, const QSize &render, const QSize &card, const QString &why);
QJsonObject upscaleStateJson();
// A feature from `render` to `out` at `quality` (HDR colour, low-resolution motion, auto-exposure), recorded into `commandBuffer`
// (a VkCommandBuffer of the frame); null with the NGX result. The caller holds an UpscaleCallScope (DLSS). Released by
// dlssReleaseFeature (which takes the scope) once no frame in flight uses it (vulkan_context.h deferRawVulkanDestroy,
// RawVulkanKind::NgxFeature).
// `model` (ABI 97): NVSDK_NGX_DLSS_Hint_Render_Preset's number, 'a' being 1. One the library no longer has draws with its
// own choice and refuses nothing (ngx_bridge.h).
constexpr int kDlssModelDefault = 0;
void *dlssCreateFeature(quint64 device, void *commandBuffer, const QSize &render, const QSize &out, int quality,
                        int model, unsigned *result); // quality: NVSDK_NGX_PerfQuality_Value (MaxQuality 2, Balanced 1)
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
// The NGX result (1: success). The caller holds an UpscaleCallScope (DLSS).
unsigned dlssEvaluate(quint64 device, void *commandBuffer, void *feature, const DlssImage &colour,
                      const DlssImage &depth, const DlssImage &motion, const DlssImage &out, const QSize &render,
                      const QPoint &inputBase, const QPoint &outBase, const QPointF &jitter, bool reset,
                      float frameTimeMs);
// P4 (ABI 79): FSR in a frame. A context from at most `maxRender` to at most `maxOut` (HDR colour, auto-exposure; the
// per-frame sizes within those), made on the render thread under an UpscaleCallScope (FSR); null with the reason.
// Released by fsrReleaseContext (which takes the scope) once no frame in flight uses it (vulkan_context.h
// deferRawVulkanDestroy, RawVulkanKind::FfxContext).
void *fsrCreateContext(quint64 physicalDevice, quint64 device, void *getDeviceProcAddr, const QSize &maxRender,
                       const QSize &maxOut, QString *why);
void fsrReleaseContext(void *context);
// An image FSR reads (in VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL; the depth through its depth aspect) or writes (the
// out, VK_IMAGE_LAYOUT_GENERAL). FFX reads and writes from the images' first row and column (no subrects).
struct FsrImage
{
    quint64 image = 0;   // VkImage
    QSize size;          // its pixels
    bool depth = false;  // D32 (else RGBA16F)
};
struct FsrFrame
{
    FsrImage colour, depth, motion, out;
    QSize render;        // the inputs' content, from (0, 0)
    QSize card;          // the out's content, from (0, 0)
    QPointF jitter;      // render pixels
    bool reset = false;
    float frameTimeMs = 1000.0f / 90.0f;
    float cameraNear = 0.1f;
    float cameraFar = 1000.0f;
    float fovY = 1.0f;   // radians
};
// The dispatch, recorded into `commandBuffer` under an UpscaleCallScope (FSR): FFX's return code (0: success).
int fsrDispatch(void *context, void *commandBuffer, const FsrFrame &frame);
} // namespace srpss_core
