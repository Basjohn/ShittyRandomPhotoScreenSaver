// The whole-scene upscale's DLSS step in a frame (19 Dec 2026, ABI 70; Docs/Guides/Upscalers_DLSS_FSR.md, Steps 3,
// P2.1). A program's upscale step ({"upscale": "dlss", ...}, mode_content.h ModePass::upscale) hands the scaled scene's
// colour, depth and motion to DLSS Super Resolution at Quality, which writes the card's colour into the out target. One
// SceneUpscale per mode content: NGX held on the device (upscalers.h dlssDeviceHold), the feature made at a size change
// and its predecessor retired on the window's frame edges, as are the image views it reads and writes through
// (vulkan_context.h deferRawVulkanDestroy). Render thread only; Vulkan only (elsewhere the step refuses with its reason).
#pragma once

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
    QRhiTexture *bias = nullptr;    // ABI 72: the current-colour bias mask (one channel, scaled), or none
    QSize render;                   // the scaled content's pixels
    QSize card;                     // the out's content pixels
    QPointF jitter;                 // this frame's, in render pixels as NGX reads it
    float frameTimeMs = 1000.0f / 90.0f;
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
    // retired view or feature is stamped with). False with the reason (nothing recorded).
    bool record(QRhi *rhi, QRhiCommandBuffer *cb, const SceneUpscaleFrame &frame, qint64 edge, QString *error);
    // The feature and views retired (the content goes, or its program changed): stamped with `edge`, released once the
    // frames in flight are done, or at the device's idle.
    void release(qint64 edge);
    // The next evaluate starts the history again (a cut: a program change, a jump of the camera).
    void reset() { m_reset = true; }
    bool live() const { return m_feature != nullptr; }
    int evaluations() const { return m_evaluations; }

private:
    struct View
    {
        quint64 image = 0;
        quint64 view = 0;
    };
    bool ensureView(View &view, QRhiTexture *texture, bool depth, qint64 edge, QString *error);
    void retireView(View &view, qint64 edge);

    quint64 m_device = 0;
    QVulkanDeviceFunctions *m_functions = nullptr;
    void *m_feature = nullptr;
    QSize m_render;
    QSize m_card;
    bool m_reset = true;
    int m_evaluations = 0;
    View m_views[5]; // colour, depth, motion, out, bias
};

} // namespace srpss_core
