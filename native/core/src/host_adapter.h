// The host adapter (D5.1): the one seam where the core meets Qt Quick's frame. A host gives the core a device, a place to
// record this frame's commands and the frame edge (HostFrameSource, frame_driver.h); nothing else in the core names a
// QQuickWindow. Two hosts behind one interface (Host):
//
// - WindowHost: a Qt Quick window the product shows (the saver, MC and both SMP hosts), rendered by Qt's render loop. On
//   Vulkan the window gets the process instance and a device of the module's before it is first shown (D6), and the
//   device lives until the window object is destroyed (facts A7); on the other backends Qt's device is used.
// - HiddenHost: a Qt Quick window driven by a QQuickRenderControl on the core's own render thread (parity, capture and
//   release-media tools, the Studio's preview), never shown. The host owns the render control and its window, so it
//   can tear down in the decided order (the frame driver, Qt's scene graph and QRhi, the window, then the device); a
//   caller hands it the Qt Quick content item to render.
//
// Attaching connects a new frame driver to the host's window (beforeRendering, a C++ direct connection); detaching stops
// it and releases its resources on the render thread; a host can be attached again. GUI thread only, except where said.
#pragma once

#include "frame_driver.h"

#include <QtCore/QByteArray>
#include <QtCore/QJsonObject>
#include <QtCore/QString>

#include <memory>

class QObject;
class QQuickItem;
class QQuickWindow;

namespace srpss_core {

enum class HostKind {
    Window, // the Qt Quick window of the saver, MC and both SMP hosts
    Hidden, // the hidden host (QQuickRenderControl: parity, capture and release-media tools, the Studio's preview)
};

// Parses "window" or "hidden"; false for anything else.
bool parseHostKind(const char *text, HostKind *kind);

class Host
{
public:
    virtual ~Host();
    virtual HostKind kind() const = 0;

    // A new frame driver connected to the host's window; false with `error` when attached already or the window is
    // gone.
    virtual bool attach(QString *error) = 0;
    // The driver stops recording and releases its resources on the render thread.
    virtual bool detach(QString *error) = 0;
    bool attached() const { return m_driver != nullptr; }

    // The probe pass (probe_pass_harness.h) on the attached driver: from the next frame; null config removes it.
    bool setProbe(const ProbeConfig *config, QString *error);
    bool requestReadback(QString *error);
    bool takeProbeResult(QJsonObject *facts, QByteArray *rgba, int *width, int *height, qint64 *frame);

    // The known-cost pass (load_pass_harness.h) on the attached driver: from the next frame; null config removes it.
    bool setLoad(const LoadConfig *config, QString *error);
    // The GPU timer (gpu_timer.h) on the attached driver, switched on or off from the next frame; its results read since
    // the last call (the attached driver's, else the one detached last).
    bool setGpuTimer(const GpuTimerConfig &config, QString *error);
    QList<GpuTimingSample> takeGpuSamples();
    // ABI 81 (phase_stamps.h): the attached driver's frame phase stamps switched on or off; the stamps since the last
    // call (the attached driver's, else the one detached last) and how many were dropped.
    bool setPhaseStamps(bool on, QString *error);
    QList<PhaseStamp> takePhaseStamps(qint64 *dropped);
    // ABI 94 (frame_work.h): what the core recorded in the window since it has one, always on (through the attached
    // driver, else the one detached last; empty before the first).
    WindowWork work() const;

    virtual QJsonObject stateJson() const;

protected:
    std::shared_ptr<FrameDriver> m_driver;     // the current attachment, or null
    std::shared_ptr<FrameDriver> m_lastDriver; // the one detached last (its record stays readable)
    int m_attachments = 0;
};

class WindowHost final : public Host
{
public:
    // Null with `error` when `object` is not a QQuickWindow, or on Vulkan when its scene graph was initialised on a
    // device that is not the module's (a window is hosted before it is first shown, D6).
    static std::unique_ptr<WindowHost> create(QObject *object, QString *error);
    ~WindowHost() override;

    HostKind kind() const override { return HostKind::Window; }
    bool attach(QString *error) override;
    bool detach(QString *error) override;
    QJsonObject stateJson() const override;
    // N3.6, checkpoint audit 11 M1 and M2 on Qt's threaded render loop (ABI 50; harness only, no environment flag;
    // Vulkan): the window's device answers Qt's next vkQueueSubmit (`sticky`: every one until the device goes) with
    // VK_ERROR_DEVICE_LOST (vulkan_context.h injectSubmitLoss), and a frame is requested. Qt's render loop meets the loss
    // itself: its graphics torn down, the record's sceneGraphInvalidated slot replacing the device (a failed creation
    // retried from the next invalidation: Qt makes its next QRhi on the device it holds, whose first frame meets the
    // loss again), the lost device destroyed at the next sceneGraphInitialized with its job service told first.
    bool injectDeviceLoss(bool sticky, QString *error);

    struct WindowRecord;

private:
    explicit WindowHost(std::shared_ptr<WindowRecord> record);
    std::shared_ptr<WindowRecord> m_record;
    std::shared_ptr<const HostFrameSource> m_source;
};

// One frame of the hidden host's Qt Quick target, read back raw: rows as the target's memory holds them (on a backend
// whose framebuffer is Y-up, OpenGL, Qt Quick's first row is the scene's bottom; the reader flips by that fact).
struct QuickReadback
{
    QByteArray rgba;
    int width = 0;
    int height = 0;
    bool yUpInFramebuffer = false;
    qint64 frame = -1;
    QString prime; // rule C after the readback (the target's next pass loads it)
};

// A hidden host's frame deadline: generous, as a first frame compiles its pipelines.
inline constexpr int kHiddenFrameDeadlineMs = 60000;

class HiddenHost final : public Host
{
public:
    // threaded: the render control's work runs on the core's own render thread (the product's form); false runs it on
    // the calling (GUI) thread, the thread probe's negative control. `width` and `height` are device pixels; the scene
    // is laid out in logical pixels, the device pixels over `dpr`. `timestamps`: Qt's QRhi is created with
    // EnableTimestamps (QQuickGraphicsConfiguration::setTimestamps), so it times its whole frames (the GPU timer's frame
    // figure, the one QRhi gives on D3D11 and D3D12); off by default, QRhi then creates no query objects of its own.
    static std::unique_ptr<HiddenHost> create(int width, int height, bool threaded, double dpr, QString *error,
                                              bool timestamps = false);
    ~HiddenHost() override;

    HostKind kind() const override { return HostKind::Hidden; }
    bool attach(QString *error) override;
    bool detach(QString *error) override;
    QJsonObject stateJson() const override;

    // The Qt Quick item it renders (parented to the window's content item, sized to it; never owned or deleted).
    bool setContent(QQuickItem *item, QString *error);
    // The device pixel ratio Qt Quick renders the same device pixels at (the render target's; the content is resized
    // to the new logical size). Call with the GIL released.
    bool setDevicePixelRatio(double dpr, QString *error);
    // `count` frames: polish on the calling thread, then begin, sync, render and end on the render thread (beforeRendering
    // drives the frame driver there). Call with the GIL released. Each frame has `deadlineMs`: one that outlives it
    // wedges the host (this call and every later one but close and stateJson refuse with the frame and the render
    // thread's step; close leaks the thread, the window, the render control and the device, which that frame holds).
    bool frames(int count, QString *error, int deadlineMs = kHiddenFrameDeadlineMs);
    // One frame, with Qt Quick's target read back at its end, under the same deadline. Call with the GIL released.
    bool readFrame(QuickReadback *out, QString *error, int deadlineMs = kHiddenFrameDeadlineMs);
    // Harness only: invalidate Qt's actual scene graph on the render thread, with the driver still connected.
    // Terminal for rendering; close remains required and idempotent.
    bool invalidateSceneGraph(QString *error);
    // N3.6, harness only (no environment flag): the next frame takes the lost path a lost device takes (the scene graph
    // invalidated, Qt's QRhi destroyed, a new device given to the window from the invalidation's slot, the lost one
    // destroyed, Qt's QRhi made again, every core object made again by its owner); a QRhi that reports its device
    // lost takes the same path by itself. `swapDevice` false (Vulkan): the rebuild keeps the device, the control of
    // the slot's setGraphicsDevice. The host's state lists each loss (device_losses).
    bool forceDeviceLoss(bool swapDevice, QString *error);
    // N3.6, checkpoint audit 11 M1, harness only (no environment flag; Vulkan): a real loss Qt's own QRhi reports. Qt's
    // queue answers its next vkQueueSubmit with VK_ERROR_DEVICE_LOST (`sticky`: every one until the device goes, as a
    // really lost device does; vulkan_context.h injectSubmitLoss), so QRhi::isDeviceLost() is true and the next frame
    // takes the lost path by itself (qrhi_lost, the fault report, the device marked lost). M2: a replacement device that
    // could not be made (vulkan_device_create_failures) is retried at each next frame, whose frames() then fails with
    // the reason until it is made; the lost device is never handed to Qt again.
    bool injectDeviceLoss(bool sticky, QString *error);
    // N3.6, harness only: a detach whose release waits for the next frame edge (inside that frame), as a window host's
    // does, instead of the hidden host's release outside any frame now: the in-frame release path (the GPU timer's
    // pool to the device's deferred queue, never a wait inside the frame) on a host the harness drives.
    bool detachAtFrameEdge(QString *error);
    // Detaches, invalidates Qt's scene graph on the render thread, deletes the render control (Qt's QRhi) and the window,
    // then destroys the device (Vulkan). Call with the GIL released. Idempotent.
    QJsonObject close();

    class RenderThread;
    struct State;

private:
    HiddenHost();
    bool renderFrames(int count, QuickReadback *readLast, QString *error, int deadlineMs);
    std::unique_ptr<State> m_state;
};

} // namespace srpss_core
