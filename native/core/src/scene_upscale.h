// The whole-scene upscale's DLSS step in a frame (19 Dec 2026, ABI 70; Docs/Guides/Upscalers_DLSS_FSR.md, "What the
// core's step does"). A program's upscale step ({"upscale": "dlss", ...}, mode_program.h ModePass::upscale) hands the
// scaled scene's
// colour, depth and motion to DLSS Super Resolution at Quality, which writes the card's colour into the out target. One
// SceneUpscale per mode content: NGX held on the device (upscalers.h upscaleDeviceRequest; P3, ABI 74: its initialisation
// off the frame, the card lifted bilinearly by a blit until DLSS is ready or where it fails), the feature made at a size
// change and its predecessor retired on the window's frame edges, as are the image views it reads and writes through
// (vulkan_context.h deferRawVulkanDestroy). Render thread only; Vulkan only (elsewhere the step refuses with its reason).
// P4 (ABI 79): FSR as the step's other method ("upscale": "fsr"): FFX's context made at the allocations' sizes and
// retired as a feature is. ABI 85: the inputs fill their images (a scaled target's allocation is exact) and any other
// size is refused: DLSS goes wrong on inputs that start below their image's first row, whatever base it is told. FFX
// writes from the first row, so where the card sits lower in the out's allocation (bucketed) it is copied there after.
// ABI 89: a feature costs about 32 ms of the frame that makes it (FSR's context 17), so a card whose size still changes
// shows its scene lifted and gets one feature once the size has held (UpscaleRule). The method then takes over in a fade.
#pragma once

#include "rhi_owned.h"
#include "upscalers.h"

#include <memory>

#include <QtCore/QElapsedTimer>
#include <QtCore/QJsonArray>
#include <QtCore/QPoint>
#include <QtCore/QPointF>
#include <QtCore/QSize>
#include <QtCore/QString>

class QRhi;
class QRhiBuffer;
class QRhiCommandBuffer;
class QRhiComputePipeline;
class QRhiSampler;
class QRhiShaderResourceBindings;
class QRhiTexture;
class QVulkanDeviceFunctions;

namespace srpss_core {

// What a feature or a context is made for.
struct UpscaleAsk
{
    UpscaleMethod method = UpscaleMethod::Dlss;
    int quality = 2;
    QSize render;
    QSize card;
    int model = kDlssModelDefault; // DLSS's, ABI 97
    bool operator==(const UpscaleAsk &other) const
    {
        return method == other.method && quality == other.quality && render == other.render && card == other.card
            && model == other.model;
    }
};

// The jitter's phases, a drawn frame each: after as many a method's history holds every edge whole.
int upscaleJitterPhases(const QSize &render, const QSize &card);

enum class UpscaleStep
{
    Method,     // the method draws the frame; its feature is made where it is missing
    LiftForNow, // the scene is lifted and the method follows: it is starting, or the card's size still changes
    Lift,       // the scene is lifted: the method refused this size, or it cannot run
};

// Which picture an upscaled card shows, record by record (ABI 89). No GPU and no clock of its own, so `upscale_steps`
// runs it alone. A size change waits for kUpscaleSettleNs without another one: a time and not a count of records,
// because a wheel's notches come 50 to 200 ms apart. The method then takes over within kUpscaleFadeRecords records, its
// jitter growing with its share: a lifted scene holds still, and its stepped edges must not change places in one frame.
constexpr qint64 kUpscaleSettleNs = 250000000;
constexpr int kUpscaleFadeRecords = 12;
class UpscaleRule
{
public:
    // The frame's step, before its jitter is packed. `waitReady`: a take's frames are the method's at every size.
    UpscaleStep next(const UpscaleAsk &ask, UpscaleHold hold, bool waitReady, qint64 nowNs);
    // The method makes nothing for this ask: it is asked again only once the ask changes.
    void refuse() { m_refused = true; }
    // The method drew the record. `share` before it: how much of the picture is the method's (1: all).
    void drew();
    float share() const;
    // The scene was lifted, by `step` (Method: another thread held the method's lock).
    void lifted(UpscaleStep step);
    // The method's history is gone with its feature (a program change): it starts again, without a fade.
    void restart();
    // Whether a card without a next frame of its own (paused) has to record again to end sharp.
    bool asksRecord() const;

private:
    UpscaleAsk m_ask;
    bool m_asked = false;
    bool m_refused = false;
    bool m_fading = false;
    UpscaleStep m_step = UpscaleStep::Lift;
    qint64 m_settledNs = 0; // from here on m_ask's feature may be made
    int m_drawn = 0;        // the method's records since it last started
};
// Harness: the rule over a list of records, each {"ms", "render": [w, h], "card": [w, h], "hold"?: "ready", "pending"
// or "failed", "wait_ready"?, "busy"?: the method's lock is taken, "refuse"?}; each answer {"step", "draws", "makes",
// "refused": a feature was asked for and not made, "share", "asks"}.
QJsonArray upscaleSteps(const QJsonArray &records);

struct SceneUpscaleFrame
{
    QRhiTexture *colour = nullptr;  // the scaled scene's colour (RGBA16F, one sample)
    QRhiTexture *depth = nullptr;   // its depth (D32F)
    QRhiTexture *motion = nullptr;  // the motion (RGBA16F, its .rg in render pixels)
    QRhiTexture *out = nullptr;     // the card's colour (RGBA16F, made with load/store)
    QSize render;                   // the scaled content's pixels
    QSize card;                     // the out's content pixels
    QPointF jitter;                 // this frame's, in render pixels as NGX reads it
    QPointF shift;                  // ABI 89: how far it moves the scene, in render pixels (right, down)
    int quality = 2;                // NVSDK_NGX_PerfQuality_Value (MaxQuality 2, Balanced 1; ABI 75)
    int model = kDlssModelDefault;  // ABI 97: DLSS's, NVSDK_NGX_DLSS_Hint_Render_Preset's number
    float frameTimeMs = 1000.0f / 90.0f;
    UpscaleMethod method = UpscaleMethod::Dlss; // ABI 79
    bool cameraKnown = false;       // ABI 79: FSR's camera, from the step's projection this frame
    float cameraNear = 0.1f;
    float cameraFar = 1000.0f;
    float fovY = 1.0f;              // radians
    quint64 objects = 0;            // SceneTargets::objectGeneration() now: a target made again is another image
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
    // ABI 79: `ask`'s method's hold (DLSS's or FSR's). ABI 89: and the size has held (UpscaleRule).
    bool decide(QRhi *rhi, const UpscaleAsk &ask);
    // ABI 89: a card that rests has to record again: its size settles, or the method's history is not whole yet. Never
    // after a record whose step drew nothing (no inputs): nothing would end the asking.
    bool asksRecord() const { return m_drewStep && m_rule.asksRecord(); }
    // ABI 89: the method's share of the frame decide() just gave it; the frame's jitter is that much of a whole one.
    float share() const { return m_rule.share(); }

private:
    struct View
    {
        quint64 image = 0;
        quint64 view = 0;
        // SceneUpscaleFrame::objects when it was made. A resize makes a target again inside the same QRhiTexture (its
        // globalResourceId stays), and frames that are lifted ask for no view meanwhile: an image made since may have
        // the number of the one this view is of.
        quint64 objects = 0;
    };
    bool ensureView(int index, QRhiTexture *texture, quint64 objects, qint64 edge, QString *error);
    // The scaled scene's content blitted onto the card's, bilinearly (no DLSS this frame).
    bool lift(QRhiCommandBuffer *cb, const SceneUpscaleFrame &f, QString *error);
    void retireView(View &view, qint64 edge);
    // Whether DLSS's feature stands for this frame; else it is made in it.
    bool hasFeature(const QSize &render, const QSize &card, int quality, int model) const
    {
        return m_feature && m_render == render && m_card == card && m_quality == quality && m_model == model;
    }
    // DLSS's frame (the caller holds its call scope); false with the reason, the out untouched or unfinished.
    bool recordDlss(QRhiCommandBuffer *cb, const SceneUpscaleFrame &f, qint64 edge, QString *error);
    // ABI 79: FSR's frame (the caller holds FSR's call scope), and the scratch image it writes
    // at `size` (made again at a change; the old one released after the frames in flight).
    bool recordFsr(QRhi *rhi, QRhiCommandBuffer *cb, const SceneUpscaleFrame &f, qint64 edge, QString *error);
    bool ensureScratch(QRhi *rhi, const QSize &size, QString *error);
    // ABI 89: no feature for this size: kept in the rule and in upscale_state().
    void refuse(const SceneUpscaleFrame &f, const QString &why);
    // ABI 89: the lifted scene mixed into the out the method just wrote, `share` of it the method's
    // (shaders/upscale_fade.comp). False with the reason: the method's picture stands alone.
    bool fade(QRhi *rhi, QRhiCommandBuffer *cb, const SceneUpscaleFrame &f, float share, QString *error);
    bool ensureFade(QRhi *rhi, const SceneUpscaleFrame &f, QString *error);
    void releaseFade();

    quint64 m_device = 0;
    QVulkanDeviceFunctions *m_functions = nullptr;
    void *m_feature = nullptr;
    QSize m_render;
    QSize m_card;
    int m_quality = 2;
    int m_model = kDlssModelDefault;     // as asked for: what runs is the library's word (upscale_state)
    bool m_reset = true;
    int m_evaluations = 0;
    int m_lifted = 0;
    bool m_methodFrame = false;          // decide's: the method draws this frame
    UpscaleRule m_rule;                  // ABI 89
    UpscaleStep m_step = UpscaleStep::Lift; // decide's answer for this frame
    bool m_drewStep = false;             // record() got as far as a picture since decide()
    quint64 m_ruleDevice = 0;            // another device may make what this one refused
    QElapsedTimer m_clock;
    UpscaleMethod m_method = UpscaleMethod::Dlss; // the method m_feature or m_fsr belongs to
    View m_views[kUpscaleViews]; // colour, depth, motion, out
    void *m_fsr = nullptr;               // ABI 79: FSR's context, from at most m_fsrMaxRender to at most m_fsrMaxOut
    QSize m_fsrMaxRender;
    QSize m_fsrMaxOut;
    RhiOwned<QRhiTexture> m_scratch; // FSR's out at (0, 0), where the card is not
    // ABI 89: the fade's kernel, made at the first one, and the textures its bindings name.
    RhiOwned<QRhiBuffer> m_fadeBlock;
    RhiOwned<QRhiSampler> m_fadeSampler;
    RhiOwned<QRhiShaderResourceBindings> m_fadeBindings;
    RhiOwned<QRhiComputePipeline> m_fadePipeline;
    QRhiTexture *m_fadeScene = nullptr;
    QRhiTexture *m_fadeOut = nullptr;
};

} // namespace srpss_core
