#include "frame_driver.h"

#include "backdrop.h"
#include "surfaces.h"
#include "vulkan_context.h" // N3.6: the device's deferred raw Vulkan objects

#include <rhi/qrhi.h>
#include <rhi/qrhi_platform.h>

#include <QtQuick/QQuickWindow>

namespace srpss_core {

namespace {

// The VkDevice a QRhi runs on (0 when it is not Vulkan).
quint64 rhiVulkanDevice(QRhi *rhi)
{
    if (!rhi || rhi->backend() != QRhi::Vulkan)
        return 0;
    const auto *handles = static_cast<const QRhiVulkanNativeHandles *>(rhi->nativeHandles());
    return handles ? quint64(reinterpret_cast<quintptr>(handles->dev)) : 0;
}

// What the edge counted since `before` is the share of `whose` record; a record without work leaves nothing, there or in
// the edge's own numbers (frame_work.h).
template <typename Recorded>
void shareWork(Recorded &whose, const FrameWork &before, FrameWork &edgeWork)
{
    const FrameWork done = edgeWork.since(before);
    if (done.isWork())
        whose.addWork(done);
    else
        edgeWork = before;
}

} // namespace

FrameDriver::FrameDriver(std::shared_ptr<const HostFrameSource> source)
    : m_source(std::move(source)), m_samples(std::make_shared<GpuSampleQueue>())
{
}

FrameDriver::~FrameDriver() = default;

void FrameDriver::connectTo(QQuickWindow *window)
{
    // The window's composited surfaces: their nodes draw only while a driver is connected to record their content.
    m_surfaces = WindowSurfaces::forWindow(window);
    m_surfaces->driverAttached();
    // C++ direct connections (D5.2): the slot runs on the thread that emits, Qt's render thread for a window, the hidden
    // host's own render thread for a render control; no Python is involved. The lambdas own the driver, so it lives as
    // long as it is connected; the window as context removes them when the window is destroyed.
    const std::shared_ptr<FrameDriver> self = shared_from_this();
    m_window = window;
    m_beforeRendering = QObject::connect(window, &QQuickWindow::beforeRendering, window,
                                         [self]() { self->onBeforeRendering(); }, Qt::DirectConnection);
    m_invalidated = QObject::connect(window, &QQuickWindow::sceneGraphInvalidated, window,
                                     [self]() { self->onSceneGraphInvalidated(); }, Qt::DirectConnection);
}

void FrameDriver::requestDetach()
{
    m_detach.storeRelease(1);
}

void FrameDriver::setProbe(const ProbeConfig *config)
{
    {
        QMutexLocker lock(&m_mutex);
        m_wantProbe = config != nullptr;
        if (config)
            m_probeConfig = *config;
    }
    m_probeGeneration.fetchAndAddOrdered(1);
}

void FrameDriver::requestReadback()
{
    m_readbackRequested.storeRelease(1);
}

void FrameDriver::setLoad(const LoadConfig *config)
{
    {
        QMutexLocker lock(&m_mutex);
        m_wantLoad = config != nullptr;
        if (config)
            m_loadConfig = *config;
    }
    m_passGeneration.fetchAndAddOrdered(1);
}

void FrameDriver::setGpuTimer(const GpuTimerConfig &config)
{
    {
        QMutexLocker lock(&m_mutex);
        m_timerConfig = config;
    }
    m_passGeneration.fetchAndAddOrdered(1);
}

QList<GpuTimingSample> FrameDriver::takeGpuSamples()
{
    return m_samples->take();
}

void FrameDriver::setPhaseStamps(bool on)
{
    bool stamping = false;
    {
        QMutexLocker lock(&m_mutex);
        stamping = !m_phaseConnections.isEmpty();
    }
    if (on == stamping || (on && (!m_window || m_disconnected.loadAcquire())))
        return;
    if (!on) {
        dropPhaseConnections();
        return;
    }
    m_phaseStamps.reset();
    QQuickWindow *window = m_window.data();
    // The ring is shared with the lambdas through the driver they own (as the frame edge's connection does).
    const std::shared_ptr<FrameDriver> self = shared_from_this();
    QList<QMetaObject::Connection> connections;
    const auto stampOn = [&](auto signal, FramePhase phase) {
        connections.append(QObject::connect(window, signal, window,
                                            [self, phase]() { self->m_phaseStamps.stamp(phase); },
                                            Qt::DirectConnection));
    };
    stampOn(&QQuickWindow::beforeFrameBegin, FramePhase::BeforeFrameBegin);
    stampOn(&QQuickWindow::beforeSynchronizing, FramePhase::BeforeSynchronizing);
    stampOn(&QQuickWindow::afterSynchronizing, FramePhase::AfterSynchronizing);
    stampOn(&QQuickWindow::beforeRenderPassRecording, FramePhase::BeforeRenderPassRecording);
    stampOn(&QQuickWindow::afterRenderPassRecording, FramePhase::AfterRenderPassRecording);
    stampOn(&QQuickWindow::afterRendering, FramePhase::AfterRendering);
    stampOn(&QQuickWindow::frameSwapped, FramePhase::FrameSwapped);
    {
        QMutexLocker lock(&m_mutex);
        m_phaseConnections = connections;
    }
    m_stampPhases.storeRelease(1);
    if (m_disconnected.loadAcquire())
        dropPhaseConnections();               // the render thread let the window go meanwhile
}

void FrameDriver::dropPhaseConnections()
{
    m_stampPhases.storeRelease(0);
    QList<QMetaObject::Connection> connections;
    {
        QMutexLocker lock(&m_mutex);
        connections.swap(m_phaseConnections);
    }
    for (const QMetaObject::Connection &c : std::as_const(connections)) // outside the lock: each holds this driver
        QObject::disconnect(c);
}

QList<PhaseStamp> FrameDriver::takePhaseStamps(qint64 *dropped)
{
    return m_phaseStamps.take(dropped);
}

WindowWork FrameDriver::work() const
{
    return m_surfaces ? m_surfaces->work() : WindowWork();
}

int FrameDriver::timerBegin(QRhi *rhi, QRhiCommandBuffer *cb, GpuPassKind kind, int pass, int part,
                            GpuUnitCounts counts)
{
    if (!m_timer)
        return -1;
    QMutexLocker lock(&m_timerMutex);
    return m_timer->begin(rhi, cb, kind, pass, part, counts);
}

int FrameDriver::unitBegin(void *owner, QRhi *rhi, QRhiCommandBuffer *cb, int pass, int part, GpuUnitCounts counts)
{
    return static_cast<FrameDriver *>(owner)->timerBegin(rhi, cb, GpuPassKind::ScenePass, pass, part, counts);
}

int FrameDriver::drawBegin(void *owner, void *commandBuffer)
{
    FrameDriver *const driver = static_cast<FrameDriver *>(owner);
    QMutexLocker lock(&driver->m_timerMutex);
    return driver->m_timer ? driver->m_timer->beginDraw(commandBuffer) : -1;
}

void FrameDriver::drawEnd(void *owner, void *commandBuffer, int query)
{
    FrameDriver *const driver = static_cast<FrameDriver *>(owner);
    QMutexLocker lock(&driver->m_timerMutex);
    if (driver->m_timer)
        driver->m_timer->endDraw(commandBuffer, query);
}

void FrameDriver::unitEnd(void *owner, QRhi *rhi, QRhiCommandBuffer *cb, int scope)
{
    static_cast<FrameDriver *>(owner)->timerEnd(rhi, cb, scope);
}

void FrameDriver::timerEnd(QRhi *rhi, QRhiCommandBuffer *cb, int scope)
{
    if (!m_timer || scope < 0)
        return;
    QMutexLocker lock(&m_timerMutex);
    m_timer->end(rhi, cb, scope);
}

bool FrameDriver::takeProbeResult(QJsonObject *facts, QByteArray *rgba, int *width, int *height, qint64 *frame)
{
    std::shared_ptr<ProbePass> pass;
    {
        QMutexLocker lock(&m_mutex);
        pass = m_pass;
    }
    return pass && pass->takeResult(facts, rgba, width, height, frame);
}

bool FrameDriver::readbackPending() const
{
    std::shared_ptr<ProbePass> pass;
    {
        QMutexLocker lock(&m_mutex);
        pass = m_pass;
    }
    return pass && pass->readbackPending();
}

void FrameDriver::setError(const QString &error)
{
    QMutexLocker lock(&m_mutex);
    m_error = error;
}

void FrameDriver::disconnectEdges()
{
    if (m_disconnected.testAndSetOrdered(0, 1)) {
        QObject::disconnect(m_beforeRendering);
        QObject::disconnect(m_invalidated);
        dropPhaseConnections();
        if (m_surfaces)
            m_surfaces->driverDetached();
    }
}

bool FrameDriver::releaseAll(QRhi *rhi, bool outsideFrame, const QString &reason)
{
    std::shared_ptr<ProbePass> pass;
    {
        QMutexLocker lock(&m_mutex);
        pass = m_pass;
    }
    const int live = pass ? pass->liveResources() : 0;
    if (pass && !pass->release(rhi, outsideFrame))
        return false; // a readback in flight: the QRhi still writes into it
    releaseLoadAndTimer(rhi, outsideFrame);
    QMutexLocker lock(&m_mutex);
    m_releaseReason = reason;
    m_releaseThread = currentThreadNumber();
    m_releasedOnGuiThread = onGuiThread();
    m_releaseLiveBefore = live;
    return true;
}

void FrameDriver::releaseLoadAndTimer(QRhi *rhi, bool outsideFrame)
{
    std::shared_ptr<LoadPass> load;
    {
        QMutexLocker lock(&m_mutex);
        load.swap(m_load);
    }
    if (load)
        load->release(); // QRhi releases the native objects once the frames that use them completed
    if (m_timer) {
        QMutexLocker lock(&m_timerMutex);
        m_timer->release(rhi, outsideFrame, windowEdge()); // N3.6: deferred inside a frame, never waited for there
        m_lastTimerState = m_timer->stateJson();
        m_timer.reset();
    }
    // Still wanted (a scene graph invalidated under an attached driver): both come back at the next frame edge.
    m_appliedPassGeneration = m_passGeneration.loadAcquire() - 1;
}

void FrameDriver::applyPassChanges(QRhi *rhi, qint64 edge)
{
    const int generation = m_passGeneration.loadAcquire();
    bool wantLoad = false;
    LoadConfig loadConfig;
    GpuTimerConfig timerConfig;
    std::shared_ptr<LoadPass> load;
    {
        QMutexLocker lock(&m_mutex);
        wantLoad = m_wantLoad;
        loadConfig = m_loadConfig;
        timerConfig = m_timerConfig;
        load = m_load;
    }
    // The known-cost pass: retuned in place while its target size holds, otherwise replaced (created by its first
    // recording, on this thread).
    std::shared_ptr<LoadPass> next;
    if (wantLoad && load && load->config().sameResources(loadConfig)) {
        load->retune(loadConfig);
        next = load;
    } else {
        if (load)
            load->release();
        if (wantLoad)
            next = std::make_shared<LoadPass>(loadConfig);
    }
    {
        QMutexLocker lock(&m_mutex);
        m_load = next;
    }
    // The timer: created when switched on; switched off it stops recording now and its objects go at the edge where the
    // frames that wrote them have completed (onBeforeRendering), unless the negative control keeps them.
    if (timerConfig.enabled) {
        QMutexLocker lock(&m_timerMutex);
        if (m_timer && m_timer->stopped()) {
            m_timer->release(rhi, false, windowEdge());
            m_lastTimerState = m_timer->stateJson();
            m_timer.reset();
        }
        if (!m_timer)
            m_timer = std::make_unique<GpuTimer>(timerConfig, m_samples);
        else
            m_timer->setWaitForResults(timerConfig.waitForResults);
    } else if (m_timer && !m_timer->stopped()) {
        QMutexLocker lock(&m_timerMutex);
        m_timer->stop(edge);
    }
    m_appliedPassGeneration = generation;
}

void FrameDriver::releaseRetiredOutsideFrame(QRhi *rhi)
{
    // N3.8: outside a frame, the window's retired job outputs go at once, after Qt's queue is idle (QRhi::finish: the
    // frames that sampled them completed). Nothing is waited for when nothing is retiring.
    if (!m_surfaces || !m_surfaces->retiring() || !rhi)
        return;
    rhi->finish();
    m_retiredReleased.fetchAndAddRelaxed(m_surfaces->releaseAllRetired());
}

void FrameDriver::releaseOutsideFrame(QRhi *rhi, const QString &reason)
{
    releaseRetiredOutsideFrame(rhi);
    if (m_released.loadAcquire())
        return;
    if (!releaseAll(rhi, true, reason)) {
        setError(QStringLiteral("%1: a readback was still in flight and no QRhi completed it").arg(reason));
        return;
    }
    if (m_detach.loadAcquire()) {
        {
            QMutexLocker lock(&m_mutex);
            m_pass.reset();
        }
        m_released.storeRelease(1);
        disconnectEdges();
    }
}

void FrameDriver::applyProbeChange(QRhi *rhi, bool outsideFrame)
{
    const int generation = m_probeGeneration.loadAcquire();
    std::shared_ptr<ProbePass> old;
    bool want = false;
    ProbeConfig config;
    {
        QMutexLocker lock(&m_mutex);
        old = m_pass;
        want = m_wantProbe;
        config = m_probeConfig;
    }
    if (old && !old->release(rhi, outsideFrame))
        return; // its readback is in flight: the change is applied at a later edge
    std::shared_ptr<ProbePass> next = want ? std::make_shared<ProbePass>(config) : nullptr;
    {
        QMutexLocker lock(&m_mutex);
        m_pass = next; // its resources are created by its first recording, on this thread
    }
    m_appliedGeneration = generation;
}

void FrameDriver::onBeforeRendering()
{
    if (m_stampPhases.loadRelaxed())
        m_phaseStamps.stamp(FramePhase::BeforeRendering);
    m_probe.hit();
    const qint64 edge = m_edges.fetchAndAddRelaxed(1) + 1;
    if (m_released.loadAcquire())
        return; // detached and released; the disconnection is under way
    QRhi *rhi = m_source->rhi();
    if (m_surfaces) {
        // N3.8: the window's frame count, and its retired job outputs whose frames completed (empty at rest: one read).
        const qint64 windowEdge = m_surfaces->noteEdge();
        if (m_surfaces->retiring() && rhi)
            m_retiredReleased.fetchAndAddRelaxed(
                m_surfaces->releaseRetired(windowEdge, rhi->resourceLimit(QRhi::FramesInFlight)));
        // N3.6: the device's raw Vulkan objects whose frames completed (none at rest: one atomic).
        if (rawVulkanPending() && rhi)
            m_rawReleased.fetchAndAddRelaxed(
                releaseRawVulkan(rhiVulkanDevice(rhi), windowEdge, rhi->resourceLimit(QRhi::FramesInFlight)));
    }
    if (m_detach.loadAcquire()) {
        m_edgesAfterDetach.fetchAndAddRelaxed(1);
        if (rhi && releaseAll(rhi, false, QStringLiteral("detached: released at the frame edge"))) {
            {
                QMutexLocker lock(&m_mutex);
                m_pass.reset();
            }
            m_released.storeRelease(1);
            disconnectEdges();
        }
        return;
    }
    if (m_probeGeneration.loadAcquire() != m_appliedGeneration)
        applyProbeChange(rhi, false);
    if (m_passGeneration.loadAcquire() != m_appliedPassGeneration)
        applyPassChanges(rhi, edge);
    std::shared_ptr<ProbePass> pass;
    std::shared_ptr<LoadPass> load;
    {
        QMutexLocker lock(&m_mutex);
        pass = m_pass;
        load = m_load;
    }
    const QList<std::shared_ptr<Surface>> surfaces = m_surfaces ? m_surfaces->dirtySurfaces()
                                                                : QList<std::shared_ptr<Surface>>();
    QRhiCommandBuffer *cb = nullptr;
    if (m_timer) {
        // The GPU timer, only while one exists (off: this pointer test is all): earlier frames' results are read
        // (latched, never waited for) and this frame's slot is made current; a stopped timer's objects go once the frames
        // that wrote them have completed.
        QMutexLocker lock(&m_timerMutex);
        cb = m_source->commandBuffer();
        m_timer->beginFrame(rhi, cb, edge);
        m_timerEdges.fetchAndAddRelaxed(1);
        if (m_timer->stopped() && !m_timer->config().keepWhenOff && m_timer->drained(rhi, edge)) {
            m_timer->release(rhi, false, windowEdge());
            m_lastTimerState = m_timer->stateJson();
            m_timer.reset();
        }
    }
    // N5.7b: a backdrop pyramid that wants a build regardless of the layer (made, woken, resized, dimming) noted it at
    // its sync; at rest the note is one atomic read.
    const bool backdropWanted = m_surfaces && m_surfaces->takeBackdropWanted();
    if (!pass && !load && surfaces.isEmpty() && !backdropWanted)
        return; // at rest: nothing to record, nothing recorded
    if (!cb)
        cb = m_source->commandBuffer();
    if (!rhi || !cb) {
        m_edgesWithoutCommandBuffer.fetchAndAddRelaxed(1);
        if (backdropWanted)
            m_surfaces->noteBackdropWanting(); // taken above, not served: kept for the next edge
        return;
    }
    // In dependency order (D5.2: background layer, backdrop pyramid, Visualizer scene, overlays): the probe and the
    // known-cost pass, then the composited surfaces (Qt Quick samples those in its own pass, after this edge). Each pass
    // is bracketed whole by the GPU timer while it is on, and what it records is counted (frame_work.h).
    FrameWork edgeWork;
    const FrameWorkScope counted(&edgeWork);
    bool recorded = false;
    if (pass) {
        const bool readback = !pass->readbackPending() && m_readbackRequested.testAndSetOrdered(1, 0);
        QString error;
        const int scope = timerBegin(rhi, cb, GpuPassKind::Probe);
        const bool probeRecorded = pass->record(rhi, cb, readback, edge, &error);
        timerEnd(rhi, cb, scope);
        if (probeRecorded) {
            recorded = true;
            m_passesRecorded.fetchAndAddRelaxed(1);
            if (readback)
                m_readbacksStarted.fetchAndAddRelaxed(1);
        } else {
            // The probe is dropped through the ordinary change at the next edge (released there, once nothing is in
            // flight), never retried every frame.
            setError(QStringLiteral("probe pass: ") + error);
            {
                QMutexLocker lock(&m_mutex);
                m_wantProbe = false;
            }
            m_probeGeneration.fetchAndAddOrdered(1);
        }
    }
    if (load) {
        // Timing "before" is the timer's negative control: an empty bracket in front of the pass.
        const bool before = load->config().timing == QLatin1String("before");
        const int scope = timerBegin(rhi, cb, GpuPassKind::Load);
        if (before)
            timerEnd(rhi, cb, scope);
        QString error;
        const bool loadRecorded = load->record(rhi, cb, &error);
        if (!before)
            timerEnd(rhi, cb, scope);
        if (loadRecorded) {
            recorded = true;
            m_loadPassesRecorded.fetchAndAddRelaxed(1);
        } else {
            setError(QStringLiteral("load pass: ") + error);
            {
                QMutexLocker lock(&m_mutex);
                m_wantLoad = false;
            }
            m_passGeneration.fetchAndAddOrdered(1); // dropped at the next edge, never retried every frame
        }
    }
    // The background layer's surfaces first (dirtySurfaces lists them first), then the backdrop pyramids built from it
    // (N5.7b), then every other surface (D5.2's order).
    bool backgroundRecorded = false;
    bool backdropsDone = false;
    auto recordBackdrops = [&]() {
        backdropsDone = true;
        if (!m_surfaces || !(backgroundRecorded || backdropWanted))
            return;
        if (recordBackdropPyramids(rhi, cb, edgeWork))
            recorded = true;
    };
    for (const std::shared_ptr<Surface> &surface : surfaces) {
        const bool background = surface->layer() == SurfaceLayer::Background;
        if (!background && !backdropsDone)
            recordBackdrops();
        bool surfaceRecorded = false;
        QString error;
        // N5.2h: under the harness's time_scene_passes (the timer on) the record's units are timed one by one instead
        // of the record whole (OpenGL's GL_TIME_ELAPSED queries cannot nest); otherwise the brackets stay null.
        const bool units = m_timer && timeScenePasses();
        const int scope = units ? -1 : timerBegin(rhi, cb, GpuPassKind::Surface);
        if (units)
            setGpuUnitBrackets(&m_unitBrackets); // made once with the driver (frame_driver.h)
        const FrameWork before = edgeWork;
        const bool surfaceOk = surface->record(rhi, cb, &surfaceRecorded, &error);
        shareWork(*surface, before, edgeWork); // a record that failed did what it did
        if (units)
            setGpuUnitBrackets(nullptr);
        timerEnd(rhi, cb, scope);
        if (!surfaceOk) {
            setError(QStringLiteral("surface: ") + error);
            continue;
        }
        if (surfaceRecorded) {
            recorded = true;
            m_surfacePassesRecorded.fetchAndAddRelaxed(1);
            backgroundRecorded = backgroundRecorded || background;
        }
    }
    if (!backdropsDone)
        recordBackdrops();
    if (m_surfaces)
        m_surfaces->addWork(edgeWork);
    if (recorded)
        m_framesRecorded.fetchAndAddRelaxed(1);
}

bool FrameDriver::recordBackdropPyramids(QRhi *rhi, QRhiCommandBuffer *cb, FrameWork &edgeWork)
{
    const QList<std::shared_ptr<BackdropPyramid>> pyramids = m_surfaces->backdrops();
    if (pyramids.isEmpty())
        return false;
    const std::shared_ptr<Surface> source = m_surfaces->backgroundSource();
    bool any = false;
    for (const std::shared_ptr<BackdropPyramid> &pyramid : pyramids) {
        if (!pyramid->needsRecord(source.get()))
            continue; // the layer recorded nothing new for it (a still's kept frame): nothing built, nothing timed
        bool built = false;
        QString error;
        const int scope = timerBegin(rhi, cb, GpuPassKind::Backdrop);
        const FrameWork before = edgeWork;
        const bool ok = pyramid->record(rhi, cb, source.get(), &built, &error);
        shareWork(*pyramid, before, edgeWork);
        timerEnd(rhi, cb, scope);
        if (!ok)
            setError(QStringLiteral("backdrop: ") + error);
        if (built) {
            any = true;
            m_backdropBuilds.fetchAndAddRelaxed(1);
        }
    }
    return any;
}

void FrameDriver::onSceneGraphInvalidated()
{
    // Render thread, outside any frame, the QRhi still alive: everything the core holds on it goes now.
    QRhi *rhi = m_source->rhi();
    releaseOutsideFrame(rhi, QStringLiteral("scene graph invalidated"));
    // N3.6, release timing (rhi_owned.h): no frame of this QRhi follows its scene graph's invalidation (a window retired
    // or hidden, the saver's exit, a lost path), so what the core and Qt Quick's nodes retired goes at this edge, outside
    // any frame: QRhi::finish() (its queue idle, then its deferred releases), then the device's raw objects. Never inside
    // a frame (a finish mid-frame blanked Vulkan presentation in d1_run, 14 Nov), never on a lost device.
    if (rhi && !rhi->isRecordingFrame() && !rhi->isDeviceLost()) {
        rhi->finish();
        m_noFrameFinishes.fetchAndAddRelaxed(1);
        m_rawReleased.fetchAndAddRelaxed(releaseAllRawVulkan(rhiVulkanDevice(rhi)));
    }
}

qint64 FrameDriver::windowEdge() const
{
    return m_surfaces ? m_surfaces->edges() : -1;
}

QJsonObject FrameDriver::stateJson() const
{
    QJsonObject o;
    o.insert(QStringLiteral("edges"), m_edges.loadRelaxed());
    o.insert(QStringLiteral("edges_on_gui_thread"), m_probe.callsOnGuiThread.loadRelaxed());
    o.insert(QStringLiteral("edges_with_python_thread_state"), m_probe.callsWithPythonThreadState.loadRelaxed());
    o.insert(QStringLiteral("edge_thread"), QString::number(m_probe.lastThread.loadRelaxed()));
    o.insert(QStringLiteral("edges_without_command_buffer"), m_edgesWithoutCommandBuffer.loadRelaxed());
    o.insert(QStringLiteral("frames_recorded"), m_framesRecorded.loadRelaxed());
    o.insert(QStringLiteral("passes_recorded"), m_passesRecorded.loadRelaxed());
    o.insert(QStringLiteral("surface_passes_recorded"), m_surfacePassesRecorded.loadRelaxed());
    o.insert(QStringLiteral("window_surfaces"), m_surfaces ? m_surfaces->count() : 0);
    o.insert(QStringLiteral("readbacks_started"), m_readbacksStarted.loadRelaxed());
    o.insert(QStringLiteral("edges_after_detach"), m_edgesAfterDetach.loadRelaxed());
    o.insert(QStringLiteral("detach_requested"), m_detach.loadRelaxed() != 0);
    o.insert(QStringLiteral("released"), m_released.loadRelaxed() != 0);
    o.insert(QStringLiteral("disconnected"), m_disconnected.loadRelaxed() != 0);
    o.insert(QStringLiteral("load_passes_recorded"), m_loadPassesRecorded.loadRelaxed());
    o.insert(QStringLiteral("gpu_timer_edges"), m_timerEdges.loadRelaxed());
    o.insert(QStringLiteral("gpu_samples_appended"), m_samples->appended());
    o.insert(QStringLiteral("gpu_samples_dropped"), m_samples->dropped());
    o.insert(QStringLiteral("retired_outputs_released"), m_retiredReleased.loadRelaxed());
    o.insert(QStringLiteral("raw_vulkan_released"), m_rawReleased.loadRelaxed());     // N3.6
    o.insert(QStringLiteral("no_frame_finishes"), m_noFrameFinishes.loadRelaxed());   // N3.6
    o.insert(QStringLiteral("backdrop_builds"), m_backdropBuilds.loadRelaxed());
    o.insert(QStringLiteral("window_backdrops"), m_surfaces ? int(m_surfaces->backdrops().size()) : 0);
    o.insert(QStringLiteral("window_edges"), m_surfaces ? m_surfaces->edges() : 0);
    o.insert(QStringLiteral("window_retire_frame_requests"), m_surfaces ? m_surfaces->frameRequests() : 0);
    o.insert(QStringLiteral("window_retiring"), m_surfaces ? m_surfaces->retiring() : false);
    {
        QMutexLocker timerLock(&m_timerMutex);
        o.insert(QStringLiteral("gpu_timer"), m_timer ? QJsonValue(m_timer->stateJson()) : QJsonValue());
        o.insert(QStringLiteral("gpu_timer_last"), m_lastTimerState.isEmpty() ? QJsonValue()
                                                                              : QJsonValue(m_lastTimerState));
    }
    QMutexLocker lock(&m_mutex);
    o.insert(QStringLiteral("load"), m_wantLoad ? QJsonValue(m_loadConfig.toJson()) : QJsonValue());
    o.insert(QStringLiteral("load_live_resources"), m_load ? m_load->liveResources() : 0);
    o.insert(QStringLiteral("gpu_timer_config"), m_timerConfig.toJson());
    o.insert(QStringLiteral("probe"), m_wantProbe ? QJsonValue(m_probeConfig.toJson()) : QJsonValue());
    o.insert(QStringLiteral("probe_live_resources"), m_pass ? m_pass->liveResources() : 0);
    o.insert(QStringLiteral("error"), m_error);
    o.insert(QStringLiteral("release_reason"), m_releaseReason);
    o.insert(QStringLiteral("release_thread"), QString::number(m_releaseThread));
    o.insert(QStringLiteral("released_on_gui_thread"), m_releasedOnGuiThread);
    o.insert(QStringLiteral("live_resources_before_release"), m_releaseLiveBefore);
    return o;
}

} // namespace srpss_core
