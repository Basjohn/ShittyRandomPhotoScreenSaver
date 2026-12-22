// The whole-scene upscale's DLSS step in a frame (19 Dec 2026, ABI 70; Docs/Guides/Upscalers_DLSS_FSR.md, Steps 3,
// P2.1). A program's upscale step ({"upscale": "dlss", ...}, mode_content.h ModePass::upscale) hands the scaled scene's
// colour, depth and motion to DLSS Super Resolution at Quality, which writes the card's colour into the out target. One
// SceneUpscale per mode content: NGX held on the device (upscalers.h upscaleDeviceRequest; P3, ABI 74: its initialisation
// off the frame, the card lifted bilinearly by a blit until DLSS is ready or where it fails), the feature made at a size
// change and its predecessor retired on the window's frame edges, as are the image views it reads and writes through
// (vulkan_context.h deferRawVulkanDestroy). Render thread only; Vulkan only (elsewhere the step refuses with its reason).
// P4 (ABI 79): FSR as the step's other method ("upscale": "fsr"): FFX's context made at the allocations' sizes and
// retired as a feature is. ABI 85: the inputs fill their images (a scaled target's allocation is exact) and any other
// size is refused: DLSS goes wrong on inputs that start below their image's first row, whatever base it is told. FFX
// writes from the first row, so where the card sits lower in the out's allocation (bucketed) it is copied there after.
#pragma once

#include "rhi_owned.h"
#include "upscalers.h"

#include <memory>

#include <QtCore/QPoint>
#include <QtCore/QPointF>
#include <QtCore/QSize>
#include <QtCore/QString>

class QRhi;
class QRhiCommandBuffer;
class QRhiTexture;
class QVulkanDeviceFunctions;

namespace srpss_core {

struct SceneUpscaleFrame
{
    QRhiTexture *colour = nullptr;  // the scaled scene's colour (RGBA16F, one sample)
    QRhiTexture *depth = nullptr;   // its depth (D32F)
    QRhiTexture *motion = nullptr;  // the motion (RGBA16F, its .rg in render pixels)
    QRhiTexture *out = nullptr;     // the card's colour (RGBA16F, made with load/store)
    QSize render;                   // the scaled content's pixels
    QSize card;                     // the out's content pixels
    QPointF jitter;                 // this frame's, in render pixels as NGX reads it
    int quality = 2;                // NVSDK_NGX_PerfQuality_Value (MaxQuality 2, Balanced 1; ABI 75)
    float frameTimeMs = 1000.0f / 90.0f;
    UpscaleMethod method = UpscaleMethod::Dlss; // ABI 79
    bool cameraKnown = false;       // ABI 79: FSR's camera, from the step's projection this frame
    float cameraNear = 0.1f;
    float cameraFar = 1000.0f;
    float fovY = 1.0f;              // radians
};

class SceneUpscale
{
public:
    SceneUpscale() = default;
    ~SceneUpscale();
    SceneUpscale(const SceneUpscale &) = delete;
    SceneUpscale &operator=(const SceneUpscale &) = delete;

    // Inside the frame, outside any pass (the caller has flushed its pending updates): the evaluate recorded between
    // beginExternal and endExternal, the textures' layouts handed back to QRhi. `edge`: the window's frame edge (what a
    // retired view or feature is stamped with). False with the reason: where the method failed or was refused the scene is
    // lifted all the same, so the card is never black.
    bool record(QRhi *rhi, QRhiCommandBuffer *cb, const SceneUpscaleFrame &frame, qint64 edge, QString *error);
    // The feature and views retired (the content goes, or its program changed): stamped with `edge`, released once the
    // frames in flight are done, or at the device's idle.
    void release(qint64 edge);
    // The next evaluate starts the history again (a cut: a program change, a jump of the camera).
    void reset() { m_reset = true; }
    bool live() const { return m_feature != nullptr || m_fsr != nullptr; }
    int evaluations() const { return m_evaluations; }
    int lifted() const { return m_lifted; }
    // ABI 75: the frame's choice, before its jitter is packed (ModeContent::pack): NGX requested on the device, and
    // DLSS draws this frame when it is ready there and no other thread holds NGX's lock; else the frame is lifted and
    // drawn unjittered. The record follows it (a frame that finds the lock taken since is lifted).
    // ABI 79: `method`'s hold (DLSS's or FSR's).
    bool decide(QRhi *rhi, UpscaleMethod method);

private:
    struct View
    {
        quint64 image = 0;
        quint64 view = 0;
    };
    bool ensureView(View &view, QRhiTexture *texture, bool depth, qint64 edge, QString *error);
    // The scaled scene's content blitted onto the card's, bilinearly (no DLSS this frame).
    bool lift(QRhiCommandBuffer *cb, const SceneUpscaleFrame &f, QString *error);
    void retireView(View &view, qint64 edge);
    // DLSS's frame (the caller holds its call scope); false with the reason, the out untouched or unfinished.
    bool recordDlss(QRhiCommandBuffer *cb, const SceneUpscaleFrame &f, qint64 edge, QString *error);
    // ABI 79: FSR's frame (the caller holds FSR's call scope), and the scratch image it writes
    // at `size` (made again at a change; the old one released after the frames in flight).
    bool recordFsr(QRhi *rhi, QRhiCommandBuffer *cb, const SceneUpscaleFrame &f, qint64 edge, QString *error);
    bool ensureScratch(QRhi *rhi, const QSize &size, QString *error);

    quint64 m_device = 0;
    QVulkanDeviceFunctions *m_functions = nullptr;
    void *m_feature = nullptr;
    QSize m_render;
    QSize m_card;
    int m_quality = 2;
    bool m_reset = true;
    int m_evaluations = 0;
    int m_lifted = 0;
    bool m_methodFrame = false;          // decide's: the method draws this frame
    UpscaleMethod m_method = UpscaleMethod::Dlss; // the method m_feature or m_fsr belongs to
    View m_views[4]; // colour, depth, motion, out
    void *m_fsr = nullptr;               // ABI 79: FSR's context, from at most m_fsrMaxRender to at most m_fsrMaxOut
    QSize m_fsrMaxRender;
    QSize m_fsrMaxOut;
    RhiOwned<QRhiTexture> m_scratch; // FSR's out at (0, 0), where the card is not
};

} // namespace srpss_core
