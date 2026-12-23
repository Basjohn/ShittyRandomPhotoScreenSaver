#include "host_adapter.h"

#include "rhi_owned.h"
#include "surfaces.h"
#include "targets.h"
#include "upscalers.h" // ABI 76: DLSS's availability in the device state
#include "vulkan_context.h"

#include <rhi/qrhi.h>
#include <rhi/qrhi_platform.h>

#include <QtCore/QAtomicPointer>
#include <QtCore/QCoreApplication>
#include <QtCore/QDeadlineTimer>
#include <QtCore/QHash>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QMetaObject>
#include <QtCore/QMutex>
#include <QtCore/QObject>
#include <QtCore/QPointer>
#include <QtCore/QThread>
#include <QtCore/QWaitCondition>
#include <QtGui/QColor>
#include <QtGui/QOffscreenSurface>
#include <QtGui/QOpenGLContext>
#include <QtGui/QOpenGLFunctions>
#include <QtQuick/QQuickGraphicsConfiguration>
#include <QtQuick/QQuickItem>
#include <QtQuick/QQuickRenderControl>
#include <QtQuick/QQuickRenderTarget>
#include <QtQuick/QQuickWindow>
#include <QtQuick/QSGRendererInterface>
// N3.6: the hidden host's rebuild after a loss destroys the render control's own QRhi (resetRhi), as Qt's threaded loop
// destroys a window's; QQuickRenderControl has no public call for it (invalidate() keeps the QRhi for a later
// initialize()). Qt6::QuickPrivate, pinned to PySide6's exact Qt like every QRhi use (CMakeLists.txt's guard).
#include <QtQuick/private/qquickrendercontrol_p.h>

#include <cmath>
#include <cstring>
#include <memory>
#include <utility>
#ifdef Q_OS_LINUX
#include <QtCore/QEvent>
#include <QtCore/qscopeguard.h>
#include <QtGui/QPlatformSurfaceEvent>
#include <limits>
#endif

namespace srpss_core {

bool parseHostKind(const char *text, HostKind *kind)
{
    if (!text || !kind)
        return false;
    if (std::strcmp(text, "window") == 0) {
        *kind = HostKind::Window;
        return true;
    }
    if (std::strcmp(text, "hidden") == 0) {
        *kind = HostKind::Hidden;
        return true;
    }
    return false;
}

namespace {

QString graphicsApiName()
{
    switch (QQuickWindow::graphicsApi()) {
    case QSGRendererInterface::OpenGL:
        return QStringLiteral("opengl");
    case QSGRendererInterface::Vulkan:
        return QStringLiteral("vulkan");
    case QSGRendererInterface::Direct3D11:
        return QStringLiteral("d3d11");
    case QSGRendererInterface::Direct3D12:
        return QStringLiteral("d3d12");
    case QSGRendererInterface::Metal:
        return QStringLiteral("metal");
    default:
        return QStringLiteral("other");
    }
}

bool onVulkan()
{
    return QQuickWindow::graphicsApi() == QSGRendererInterface::Vulkan;
}

QJsonArray stringsJson(const QStringList &list)
{
    QJsonArray a;
    for (const QString &s : list)
        a.append(s);
    return a;
}

// The Qt Quick window's frame (render thread, inside beforeRendering): Qt's QRhi and this frame's command buffer, the
// swapchain's for a window Qt presents, the redirected one for a window rendering into a QQuickRenderTarget.
class WindowFrameSource final : public HostFrameSource
{
public:
    explicit WindowFrameSource(QQuickWindow *window) : m_window(window) {}
    QRhi *rhi() const override { return m_window->rhi(); }
    QRhiCommandBuffer *commandBuffer() const override
    {
        QSGRendererInterface *rif = m_window->rendererInterface();
        if (!rif)
            return nullptr;
        auto *swapchain = static_cast<QRhiSwapChain *>(
            rif->getResource(m_window, QSGRendererInterface::RhiSwapchainResource));
        if (swapchain)
            return swapchain->currentFrameCommandBuffer();
        return static_cast<QRhiCommandBuffer *>(
            rif->getResource(m_window, QSGRendererInterface::RhiRedirectCommandBuffer));
    }

private:
    QQuickWindow *m_window; // valid whenever the window emits (the only time this is called)
};

// The render control's frame (the hidden host's render thread).
class ControlFrameSource final : public HostFrameSource
{
public:
    explicit ControlFrameSource(QQuickRenderControl *control) : m_control(control) {}
    QRhi *rhi() const override { return m_control->rhi(); }
    QRhiCommandBuffer *commandBuffer() const override { return m_control->commandBuffer(); }

private:
    QQuickRenderControl *m_control; // valid while the host's window emits (the host deletes both together)
};

} // namespace

// ------------------------------------------------------------------------------------------------- Host

Host::~Host() = default;

bool Host::setProbe(const ProbeConfig *config, QString *error)
{
    if (!m_driver) {
        *error = QStringLiteral("the host is not attached");
        return false;
    }
    m_driver->setProbe(config);
    return true;
}

bool Host::requestReadback(QString *error)
{
    if (!m_driver) {
        *error = QStringLiteral("the host is not attached");
        return false;
    }
    m_driver->requestReadback();
    return true;
}

bool Host::takeProbeResult(QJsonObject *facts, QByteArray *rgba, int *width, int *height, qint64 *frame)
{
    return m_driver && m_driver->takeProbeResult(facts, rgba, width, height, frame);
}

bool Host::setLoad(const LoadConfig *config, QString *error)
{
    if (!m_driver) {
        *error = QStringLiteral("the host is not attached");
        return false;
    }
    m_driver->setLoad(config);
    return true;
}

bool Host::setGpuTimer(const GpuTimerConfig &config, QString *error)
{
    if (!m_driver) {
        *error = QStringLiteral("the host is not attached");
        return false;
    }
    m_driver->setGpuTimer(config);
    return true;
}

bool Host::setPhaseStamps(bool on, QString *error)
{
    if (!m_driver) {
        *error = QStringLiteral("the host is not attached");
        return false;
    }
    m_driver->setPhaseStamps(on);
    return true;
}

QList<PhaseStamp> Host::takePhaseStamps(qint64 *dropped)
{
    *dropped = 0;
    if (m_driver)
        return m_driver->takePhaseStamps(dropped);
    return m_lastDriver ? m_lastDriver->takePhaseStamps(dropped) : QList<PhaseStamp>();
}

QList<GpuTimingSample> Host::takeGpuSamples()
{
    if (m_driver)
        return m_driver->takeGpuSamples();
    return m_lastDriver ? m_lastDriver->takeGpuSamples() : QList<GpuTimingSample>();
}

QJsonObject Host::stateJson() const
{
    QJsonObject o;
    o.insert(QStringLiteral("kind"), kind() == HostKind::Window ? QStringLiteral("window") : QStringLiteral("hidden"));
    o.insert(QStringLiteral("graphics_api"), graphicsApiName());
    o.insert(QStringLiteral("attached"), m_driver != nullptr);
    o.insert(QStringLiteral("attachments"), m_attachments);
    o.insert(QStringLiteral("driver"), m_driver ? QJsonValue(m_driver->stateJson()) : QJsonValue());
    o.insert(QStringLiteral("previous_driver"), m_lastDriver ? QJsonValue(m_lastDriver->stateJson()) : QJsonValue());
    o.insert(QStringLiteral("gui_thread"), QString::number(currentThreadNumber()));
    return o;
}

// ------------------------------------------------------------------------------------------------- WindowHost

// What the core keeps per Qt Quick window, from its first host to the window's destruction: the module's device on
// Vulkan (it must outlive the QQuickWindow object, facts A7) and whether the window still exists.
//
// N3.6, device loss (research N3 section 11; Current_Plan.md item 8b): Qt's threaded loop meets the loss in beginFrame,
// endFrame or the swapchain's creation, tears its graphics down on the render thread (the scene graph invalidated, which
// emits sceneGraphInvalidated with its QRhi still alive, then its QRhi destroyed) and makes a new QRhi at the next
// frame, on the device the window was given (QQuickWindowPrivate's stored device objects). A lost VkDevice stays lost,
// so the record's sceneGraphInvalidated slot (render thread, direct) makes a new device and gives it to the window
// before Qt's next QRhi; the lost one is destroyed at the window's next sceneGraphInitialized (render thread: Qt's new
// QRhi exists, the old one is gone). Every core object is made again by its own owner from what it keeps (the items'
// nodes, their streams' last records; textures and meshes through their owners' lost edges). OpenGL has no device of
// ours: Qt's new context is the rebuild, and the loss is only counted.
struct WindowHost::WindowRecord
{
    QQuickWindow *window = nullptr; // valid while !destroyed
    bool destroyed = false;
    mutable QMutex mutex;           // guards the members below (the render thread replaces the device after a loss)
    std::unique_ptr<VulkanDevice> device;
    std::unique_ptr<VulkanDevice> lostDevice; // replaced after a loss; destroyed once Qt's QRhi on it is gone
    QJsonObject deviceFacts;
    QJsonObject qtPipelineCache;    // N3.6 defect (22 Nov): Qt Quick's own cache file named for the window (applyTo)
    QStringList deviceTeardown;
    QJsonArray deviceLosses;        // one record per loss the window met
#ifdef Q_OS_LINUX
    LinuxVulkanAdmission admission;
    quint64 surfaceGeneration = 0;
    bool initialAdmission = true;
    bool surfaceTerminal = false;
    bool surfaceErrorQueued = false;
    QString surfaceError;
    std::unique_ptr<QObject> surfaceObserver; // GUI lifetime; weak record in the observer avoids an ownership cycle
#endif
};

namespace {

#ifdef Q_OS_LINUX
// Called on GUI or during the render-thread invalidation. Record the terminal state first, then queue exactly one
// GUI signal without consulting a window/observer on the render thread. External direct slots may delete the window.
void queueLinuxSurfaceFailure(const std::shared_ptr<WindowHost::WindowRecord> &record, const QString &reason)
{
    {
        QMutexLocker lock(&record->mutex);
        record->admission.valid = false;
        record->surfaceTerminal = true;
        if (record->surfaceErrorQueued)
            return;
        record->surfaceError = reason;
        record->surfaceErrorQueued = true;
    }
    qCritical("[PLATFORM] Linux Vulkan surface/device admission failed: %s", qPrintable(reason));
    const std::weak_ptr<WindowHost::WindowRecord> weak(record);
    const bool queued = QMetaObject::invokeMethod(QCoreApplication::instance(), [weak]() {
        const auto r = weak.lock();
        if (!r)
            return;
        QString error;
        QQuickWindow *target = nullptr;
        {
            QMutexLocker lock(&r->mutex);
            if (r->destroyed || !r->window || !r->surfaceTerminal)
                return;
            target = r->window;
            error = r->surfaceError;
        }
        const QPointer<QQuickWindow> window(target); // GUI only; no event dispatch occurred since the guarded read
        if (!window)
            return;
        window->sceneGraphError(QQuickWindow::ContextNotAvailable, error);
        // No window/record access after the signal: a direct receiver can have destroyed either owner.
    }, Qt::QueuedConnection);
    if (!queued)
        qCritical("[PLATFORM] Linux Vulkan surface error could not be queued during application teardown");
}

// Application filters precede Qt's later window filter, which waits for render-thread swapchain teardown. Only
// this record owns the observer. Other GUI events pay one pointer comparison, never a surface/driver query.
class LinuxSurfaceObserver final : public QObject
{
public:
    explicit LinuxSurfaceObserver(const std::shared_ptr<WindowHost::WindowRecord> &record)
        : m_record(record), m_window(record->window), m_application(QCoreApplication::instance())
    {
        m_application->installEventFilter(this);
    }
    ~LinuxSurfaceObserver() override
    {
        if (m_application)
            m_application->removeEventFilter(this);
    }

protected:
    bool eventFilter(QObject *watched, QEvent *event) override
    {
        if (watched != m_window)
            return false;
        const auto kind = event->type();
        if (kind != QEvent::PlatformSurface && kind != QEvent::Expose && kind != QEvent::UpdateRequest)
            return false;
        const auto record = m_record.lock();
        if (!record)
            return false;
        if (kind != QEvent::PlatformSurface) {
            // Negative exposure must reach Qt's obscurity path. No render-thread Qt/window query is involved.
            if (kind == QEvent::Expose && !m_window->isExposed())
                return false;
            QMutexLocker lock(&record->mutex);
            return !record->admission.valid;
        }
        const auto surfaceKind = static_cast<QPlatformSurfaceEvent *>(event)->surfaceEventType();
        if (surfaceKind == QPlatformSurfaceEvent::SurfaceAboutToBeDestroyed) {
            QMutexLocker lock(&record->mutex);
            record->admission.valid = false;
            return false; // unlock before Qt's object filter waits; its invalidation slot needs the same mutex
        }
        LinuxVulkanAdmission expected;
        quint64 generation = 0;
        bool overflow = false;
        {
            QMutexLocker lock(&record->mutex);
            record->admission.valid = false;
            if (record->destroyed || record->surfaceTerminal)
                return false;
            overflow = record->surfaceGeneration == std::numeric_limits<quint64>::max();
            if (!overflow)
                generation = ++record->surfaceGeneration;
            if (record->initialAdmission)
                return false; // the outer initial create admits once platform creation returned
            expected = record->admission;
        }
        LinuxVulkanAdmission admitted;
        QString error;
        if (overflow || !admitLinuxVulkanWindow(m_window, generation, &expected, &admitted, &error)) {
            queueLinuxSurfaceFailure(record, overflow ? QStringLiteral("Linux Vulkan surface generation exhausted") : error);
            return false;
        }
        {
            QMutexLocker lock(&record->mutex);
            if (!record->destroyed && !record->surfaceTerminal && record->surfaceGeneration == generation)
                record->admission = admitted;
        }
        return false;
    }

private:
    std::weak_ptr<WindowHost::WindowRecord> m_record;
    QQuickWindow *m_window; // comparison only on unrelated events; registry/GUI destruction owns its lifetime
    QPointer<QCoreApplication> m_application;
};
#endif

QHash<QQuickWindow *, std::shared_ptr<WindowHost::WindowRecord>> &windowRecords()
{
    // Never destroyed (README.md, "Module state"): a record owns its window's device.
    static auto &records = *new QHash<QQuickWindow *, std::shared_ptr<WindowHost::WindowRecord>>;
    return records;
}

QJsonObject deviceFactsJson(const VulkanDevice &device)
{
    QJsonObject facts;
    facts.insert(QStringLiteral("vk_device"), QString::number(device.device()));
    facts.insert(QStringLiteral("queue_family"), qint64(device.family()));
    facts.insert(QStringLiteral("queues"), qint64(device.queues()));
    facts.insert(QStringLiteral("job_service"), device.jobService() != nullptr);
    facts.insert(QStringLiteral("device_fault"), device.deviceFaultEnabled());
    facts.insert(QStringLiteral("name"), device.deviceName());
    facts.insert(QStringLiteral("earlier_windows"), device.earlierWindows()); // ABI 88: > 0: a kept device
    // ABI 50 (D6 / N6.7 readiness): the device's own mesh-shader probe, so a replacement after a loss shows its reprobe.
    facts.insert(QStringLiteral("mesh_shader"), vulkanDeviceFacts(device.device()).value(QStringLiteral("mesh_shader")));
    return facts;
}

// ABI 76, 79: a device's facts with DLSS's and FSR's availability as they stand now (the probe answers after the device
// is made).
QJsonObject withLiveUpscalers(QJsonObject facts)
{
    const quint64 device = facts.value(QStringLiteral("vk_device")).toString().toULongLong();
    if (device) {
        const QJsonObject methods = upscaleAvailabilityOf(device);
        facts.insert(QStringLiteral("dlss"), methods.value(QStringLiteral("dlss")));
        facts.insert(QStringLiteral("fsr"), methods.value(QStringLiteral("fsr")));
    }
    return facts;
}

// The VkDevice a QRhi runs on (0 when it is not Vulkan).
quint64 qrhiDevice(QRhi *rhi)
{
    if (!rhi || rhi->backend() != QRhi::Vulkan)
        return 0;
    const auto *handles = static_cast<const QRhiVulkanNativeHandles *>(rhi->nativeHandles());
    return handles ? quint64(reinterpret_cast<quintptr>(handles->dev)) : 0;
}

void replaceLast(QJsonArray *list, const QJsonObject &entry)
{
    if (!list->isEmpty())
        list->replace(list->size() - 1, entry);
}

// N3.6, the render thread, in sceneGraphInvalidated after a loss (the lost device's QRhi still alive), or the hidden
// host's retry: the device marked lost (the fault detail logged once for it; its destruction tells its job service, audit
// 11 L2), then a new device made and given to the window. `device` becomes the new one and `lostDevice` the lost one (an
// earlier lost one, whose QRhi went before this one was made, is destroyed first). Fills the loss record (each attempt
// counted, each failure's reason kept); false (the device kept) when no new device could be made.
//
// Audit 11 M2, a failed creation is retried, never left: a window's Qt makes its next QRhi on the device it holds (the
// lost one), its next frame meets the loss again (a lost device stays lost) and this runs again from that invalidation;
// the hidden host never hands Qt a device it could not replace and retries at its next frame (HiddenHost::State::recover).
bool replaceDevice(QQuickWindow *window, bool reallyLost, std::unique_ptr<VulkanDevice> *device,
                   std::unique_ptr<VulkanDevice> *lostDevice, QJsonObject *loss
#ifdef Q_OS_LINUX
                   , const LinuxVulkanAdmission &admission
#endif
                   )
{
    if (!*device)
        return false;
    loss->insert(QStringLiteral("old_device"), QString::number((*device)->device()));
    if (reallyLost) {
        // A forced loss (the harness) leaves the device alive: the query is for a lost device only, once per device.
        if ((*device)->markLost()) {
            const QJsonObject fault = (*device)->faultReport();
            loss->insert(QStringLiteral("fault"), fault);
            qWarning("srpss native core: the Vulkan device %s was lost; VK_EXT_device_fault: %s",
                     QString::number((*device)->device()).toUtf8().constData(),
                     QJsonDocument(fault).toJson(QJsonDocument::Compact).constData());
        } else {
            loss->insert(QStringLiteral("device_already_lost"), true); // a retry: its fault was logged before
        }
    }
    if (*lostDevice) {
        loss->insert(QStringLiteral("earlier_lost_device_teardown"), stringsJson((*lostDevice)->destroy()));
        lostDevice->reset();
    }
    loss->insert(QStringLiteral("replacement_attempts"), loss->value(QStringLiteral("replacement_attempts")).toInt() + 1);
    QString error;
#ifdef Q_OS_LINUX
    std::unique_ptr<VulkanDevice> fresh;
    if (admission.valid)
        fresh = VulkanDevice::create(admission, &error);
    else
        error = QStringLiteral("Linux Vulkan surface admission was revoked; replacement waits for a current surface");
#else
    std::unique_ptr<VulkanDevice> fresh = VulkanDevice::create(&error);
#endif
    if (!fresh) {
        QJsonArray failures = loss->value(QStringLiteral("replacement_failures")).toArray();
        failures.append(error);
        loss->insert(QStringLiteral("replacement_failures"), failures);
        loss->insert(QStringLiteral("error"), QStringLiteral("no new device: ") + error);
        loss->insert(QStringLiteral("device_swapped"), false);
        return false;
    }
    loss->remove(QStringLiteral("error")); // a retry that succeeded (the failures stay listed)
    fresh->giveDeviceTo(window);
    loss->insert(QStringLiteral("new_device"), QString::number(fresh->device()));
    loss->insert(QStringLiteral("device_swapped"), true);
    *lostDevice = std::move(*device);
    *device = std::move(fresh);
    return true;
}

} // namespace

std::unique_ptr<WindowHost> WindowHost::create(QObject *object, QString *error)
{
    auto *window = qobject_cast<QQuickWindow *>(object);
    if (!window) {
        *error = QStringLiteral("a host hands over a QQuickWindow; this object is not one");
        return {};
    }
    std::shared_ptr<WindowRecord> record = windowRecords().value(window);
#ifdef Q_OS_LINUX
    bool rollbackHandle = false;
    // Declared after record: cleanup runs while its observer/device and the adopted instance are still alive.
    auto initialSurfaceCleanup = qScopeGuard([target = QPointer<QQuickWindow>(window),
                                              originalInstance = window->vulkanInstance(),
                                              originalSurfaceType = window->surfaceType(), &rollbackHandle]() {
        if (!rollbackHandle || !target)
            return;
        if (target->handle())
            target->destroy(); // only this attempt's native handle; no QObject deletion or record lock
        if (target) {
            target->setVulkanInstance(originalInstance); // do not leave a failed attempt's adopting instance borrowed
            target->setSurfaceType(originalSurfaceType);
        }
    });
#endif
    if (!record) {
        record = std::make_shared<WindowRecord>();
        record->window = window;
        if (onVulkan()) {
            // D6: the module's device, given to Qt Quick before the scene graph initialises; refused afterwards (Qt
            // would already render on a device of its own).
            if (window->isSceneGraphInitialized() || window->rhi()) {
                *error = QStringLiteral("on Vulkan a window is hosted before it is first shown: its scene graph runs on "
                                        "a device that is not the module's (D6)");
                return {};
            }
#ifdef Q_OS_LINUX
            // Initial admission creates a native resource before a device. A pre-existing handle has another
            // cleanup owner; reject it before mutation instead of borrowing it into an unowned failed attempt.
            if (window->handle()) {
                *error = QStringLiteral("Linux Vulkan hosts are attached before platform-handle creation");
                return {};
            }
            rollbackHandle = true;
            record->surfaceObserver.reset(new LinuxSurfaceObserver(record));
            if (!prepareLinuxVulkanWindow(window, error))
                return {};
            if (!record->surfaceGeneration) {
                *error = QStringLiteral("Linux platform creation delivered no observed SurfaceCreated generation");
                return {};
            }
            LinuxVulkanAdmission admitted;
            if (!admitLinuxVulkanWindow(window, record->surfaceGeneration, nullptr, &admitted, error))
                return {};
            {
                QMutexLocker lock(&record->mutex);
                record->admission = admitted;
                record->initialAdmission = false;
            }
            record->device = takeKeptDevice(record->admission); // ABI 88: an earlier window's, at rest
            if (!record->device)
                record->device = VulkanDevice::create(record->admission, error);
#else
            record->device = takeKeptDevice();
            if (!record->device)
                record->device = VulkanDevice::create(error);
#endif
            if (!record->device)
                return {};
            record->qtPipelineCache = record->device->applyTo(window);
            record->deviceFacts = deviceFactsJson(*record->device);
        }
        // GUI thread, after Qt's render thread released the window's scene graph and QRhi (the window's destructor
        // waits for that): the device rests for the next window (ABI 88, the product: keepWindowDevice) or goes now
        // (vkDeviceWaitIdle, vkDestroyDevice, resetDeviceFunctions), and a lost one whose replacement's QRhi never came
        // goes.
        std::weak_ptr<WindowRecord> weak = record;
        QObject::connect(window, &QObject::destroyed, [weak, window](QObject *) {
            const std::shared_ptr<WindowRecord> r = weak.lock(); // before the registry lets go of it
            windowRecords().remove(window);
            if (r) {
#ifdef Q_OS_LINUX
                {
                    QMutexLocker lock(&r->mutex);
                    r->admission.valid = false;
                }
                r->surfaceObserver.reset(); // GUI; uninstall outside the record lock
#endif
                QMutexLocker lock(&r->mutex);
                r->destroyed = true;
                r->window = nullptr;
                if (r->lostDevice) {
                    r->deviceTeardown = r->lostDevice->destroy();
                    r->lostDevice.reset();
                }
                if (r->device && !keepWindowDevice(&r->device, &r->deviceTeardown)) {
                    r->deviceTeardown += r->device->destroy();
                    r->device.reset();
                }
            }
        });
        // N3.6, the loss (render thread, direct): after Qt met a lost device, its scene graph's invalidation replaces the
        // device before Qt's next QRhi; the next initialisation destroys the lost one (its QRhi is gone by then).
        // Ordinary invalidations (a hidden window's, the window's close) find the QRhi alive and do nothing.
        QObject::connect(window, &QQuickWindow::sceneGraphInvalidated, window, [weak, window]() {
            const std::shared_ptr<WindowRecord> r = weak.lock();
            QRhi *rhi = window->rhi();
            if (!r || !rhi || !rhi->isDeviceLost())
                return;
            QJsonObject loss;
            loss.insert(QStringLiteral("reason"), QStringLiteral("lost"));
            loss.insert(QStringLiteral("qrhi_lost"), true); // the slot's gate: Qt's own QRhi reported the loss
            loss.insert(QStringLiteral("qrhi_device_before"), QString::number(qrhiDevice(rhi)));
            loss.insert(QStringLiteral("backend"), QString::fromLatin1(rhi->backendName()));
            loss.insert(QStringLiteral("invalidated_thread"), QString::number(currentThreadNumber()));
            loss.insert(QStringLiteral("invalidated_on_gui_thread"), onGuiThread());
#ifdef Q_OS_LINUX
            QString surfaceFailure;
            {
#endif
            QMutexLocker lock(&r->mutex);
#ifdef Q_OS_LINUX
            if (rhi->backend() == QRhi::Vulkan) {
                if (replaceDevice(window, true, &r->device, &r->lostDevice, &loss, r->admission)) {
                    r->deviceFacts = deviceFactsJson(*r->device);
                } else {
                    // Never re-expose a recreated surface on the lost device after revoked/failed replacement.
                    surfaceFailure = loss.value(QStringLiteral("error")).toString();
                    if (surfaceFailure.isEmpty())
                        surfaceFailure = QStringLiteral("Linux Vulkan lost window has no replacement device");
                    r->admission.valid = false;
                    r->surfaceTerminal = true;
                    if (r->surfaceError.isEmpty())
                        r->surfaceError = surfaceFailure;
                }
            }
#else
            if (rhi->backend() == QRhi::Vulkan && replaceDevice(window, true, &r->device, &r->lostDevice, &loss))
                r->deviceFacts = deviceFactsJson(*r->device);
#endif
            r->deviceLosses.append(loss);
#ifdef Q_OS_LINUX
            }
            if (!surfaceFailure.isEmpty())
                queueLinuxSurfaceFailure(r, surfaceFailure);
#endif
        }, Qt::DirectConnection);
        QObject::connect(window, &QQuickWindow::sceneGraphInitialized, window, [weak, window]() {
            const std::shared_ptr<WindowRecord> r = weak.lock();
            if (!r)
                return;
            QMutexLocker lock(&r->mutex);
            if (!r->lostDevice)
                return; // the window's first initialisation, or a rebuild that kept its device
            QJsonObject loss = r->deviceLosses.isEmpty() ? QJsonObject() : r->deviceLosses.last().toObject();
            const quint64 rebuiltOn = qrhiDevice(window->rhi());
            loss.insert(QStringLiteral("qrhi_device"), QString::number(rebuiltOn));
            loss.insert(QStringLiteral("rebuilt_on_new_device"), r->device && rebuiltOn == r->device->device());
            loss.insert(QStringLiteral("lost_device_teardown"), stringsJson(r->lostDevice->destroy()));
            loss.insert(QStringLiteral("lost_device_destroyed_thread"), QString::number(currentThreadNumber()));
            r->lostDevice.reset();
            replaceLast(&r->deviceLosses, loss);
        }, Qt::DirectConnection);
        windowRecords().insert(window, record);
    }
    std::unique_ptr<WindowHost> host(new WindowHost(record));
    if (!host->attach(error))
        return {};
#ifdef Q_OS_LINUX
    initialSurfaceCleanup.dismiss(); // record registry/destruction connections and the attached host now own lifetime
#endif
    return host;
}

WindowHost::WindowHost(std::shared_ptr<WindowRecord> record)
    : m_record(std::move(record)), m_source(std::make_shared<WindowFrameSource>(m_record->window))
{
}

WindowHost::~WindowHost()
{
    QString ignored;
    if (m_driver)
        detach(&ignored);
}

bool WindowHost::attach(QString *error)
{
    if (m_record->destroyed) {
        *error = QStringLiteral("the window was destroyed");
        return false;
    }
    if (m_driver) {
        *error = QStringLiteral("the host is attached already");
        return false;
    }
    m_driver = std::make_shared<FrameDriver>(m_source);
    m_driver->connectTo(m_record->window);
    ++m_attachments;
    m_record->window->update(); // the first edge comes with the next frame
    return true;
}

bool WindowHost::detach(QString *error)
{
    if (!m_driver) {
        *error = QStringLiteral("the host is not attached");
        return false;
    }
    m_driver->requestDetach();
    m_lastDriver = m_driver;
    m_driver.reset();
    // The release happens on Qt's render thread at the next frame edge (or at the scene graph's invalidation): ask for
    // that frame. A window that renders no more frames releases when its scene graph goes.
    if (!m_record->destroyed && m_record->window)
        m_record->window->update();
    return true;
}

QJsonObject WindowHost::stateJson() const
{
    QJsonObject o = Host::stateJson();
    o.insert(QStringLiteral("window_destroyed"), m_record->destroyed);
    {
        QMutexLocker lock(&m_record->mutex);
        o.insert(QStringLiteral("device"), withLiveUpscalers(m_record->deviceFacts));
        o.insert(QStringLiteral("qt_pipeline_cache"), m_record->qtPipelineCache);
        o.insert(QStringLiteral("device_alive"), m_record->device != nullptr);
        o.insert(QStringLiteral("lost_device_alive"), m_record->lostDevice != nullptr);
        o.insert(QStringLiteral("device_teardown"), stringsJson(m_record->deviceTeardown));
        o.insert(QStringLiteral("device_losses"), m_record->deviceLosses);
        o.insert(QStringLiteral("device_lost_marked"), m_record->device ? m_record->device->lost() : false);
#ifdef Q_OS_LINUX
        if (m_record->admission.instance) {
            const auto &a = m_record->admission;
            o.insert(QStringLiteral("linux_surface"), QJsonObject {
                {QStringLiteral("kind"), QStringLiteral("window_surface")}, {QStringLiteral("valid"), a.valid},
                {QStringLiteral("generation"), QString::number(m_record->surfaceGeneration)},
                {QStringLiteral("admitted_generation"), QString::number(a.generation)}, {QStringLiteral("qpa"), a.qpa},
                {QStringLiteral("instance"), QString::number(a.instance)}, {QStringLiteral("physical_device"), QString::number(a.physicalDevice)},
                {QStringLiteral("family"), qint64(a.family)}, {QStringLiteral("surface"), QString::number(a.surface)},
                {QStringLiteral("terminal"), m_record->surfaceTerminal}, {QStringLiteral("error"), m_record->surfaceError} });
        }
#endif
    }
    o.insert(QStringLiteral("vulkan_live_devices"), vulkanLiveDevices()); // ABI 50: the window loss rounds' reading
    if (!m_record->destroyed && m_record->window)
        o.insert(QStringLiteral("scene_graph_initialized"), m_record->window->isSceneGraphInitialized());
    return o;
}

bool WindowHost::injectDeviceLoss(bool sticky, QString *error)
{
    if (m_record->destroyed || !m_record->window) {
        *error = QStringLiteral("the window was destroyed");
        return false;
    }
    {
        // The record's lock, then the injection's (the render thread's device destruction takes them in that order).
        QMutexLocker lock(&m_record->mutex);
        if (!m_record->device) {
            *error = QStringLiteral("a submit that reports the device lost is Vulkan's: this window has no device of the "
                                    "module's");
            return false;
        }
        if (!injectSubmitLoss(m_record->device->device(), m_record->device->family(), sticky, error))
            return false;
    }
    m_record->window->update(); // a frame whose submit meets the loss
    return true;
}

// ------------------------------------------------------------------------------------------------- HiddenHost

// Runs work on the hidden host's render thread while the calling thread waits, as Qt's threaded render loop blocks the
// GUI thread during sync (native/spike_p1's RenderThreadHost). Not threaded: the work runs on the calling thread.
class HiddenHost::RenderThread
{
public:
    explicit RenderThread(bool threaded) : m_threaded(threaded)
    {
        if (!m_threaded)
            return;
        m_thread.reset(new QThread);
        m_thread->setObjectName(QStringLiteral("srpss-core-hidden-render"));
        m_context = new QObject;
        m_context->moveToThread(m_thread.get());
        m_thread->start();
    }

    ~RenderThread()
    {
        if (!m_threaded)
            return;
        QObject *context = m_context;
        QMetaObject::invokeMethod(context, [context]() { delete context; }, Qt::BlockingQueuedConnection);
        m_thread->quit();
        m_thread->wait();
    }

    QThread *thread() const { return m_thread.get(); }
    bool threaded() const { return m_threaded; }

    // A template, not std::function (whose call path lives in msvcp140.dll, which the core never imports).
    template <typename Work>
    void run(Work work)
    {
        if (!m_threaded) {
            work();
            return;
        }
        QMetaObject::invokeMethod(m_context, std::move(work), Qt::BlockingQueuedConnection);
    }

    // run, waiting at most `deadlineMs`: false when the work has not finished by then (it still runs to its end on the
    // render thread, so it must capture nothing of the caller's stack: its results go through the heap).
    template <typename Work>
    bool runWithin(Work work, int deadlineMs)
    {
        if (!m_threaded) {
            work();
            return true;
        }
        struct Done
        {
            QMutex mutex;
            QWaitCondition settled;
            bool finished = false;
        };
        const std::shared_ptr<Done> done = std::make_shared<Done>();
        QMetaObject::invokeMethod(m_context, [work, done]() mutable {
            work();
            QMutexLocker lock(&done->mutex);
            done->finished = true;
            done->settled.wakeAll();
        }, Qt::QueuedConnection);
        QMutexLocker lock(&done->mutex);
        const QDeadlineTimer deadline(deadlineMs);
        while (!done->finished) {
            if (!done->settled.wait(&done->mutex, deadline))
                break;
        }
        return done->finished;
    }

private:
    bool m_threaded;
    std::unique_ptr<QThread> m_thread;
    QObject *m_context = nullptr;
};

struct HiddenHost::State
{
    int width = 0;  // device pixels
    int height = 0;
    double dpr = 1.0;
    bool timestamps = false;
    QQuickRenderControl *control = nullptr; // owned
    QQuickWindow *window = nullptr;         // owned
    std::unique_ptr<RenderThread> thread;
    std::shared_ptr<const HostFrameSource> source;
    std::unique_ptr<VulkanDevice> device;
#ifdef Q_OS_LINUX
    LinuxVulkanAdmission admission; // graphics-only: never acquires a platform window or surface
#endif
    // OpenGL: the window Qt's context falls back to. The GUI thread's, as Qt's threaded loop keeps it (see below).
    QOffscreenSurface *fallbackSurface = nullptr;
    ColorTarget target; // Qt Quick's own target (render thread)
    QPointer<QQuickItem> content;
    bool initialized = false;
    bool sceneGraphInvalidated = false;
    bool closed = false;
    // A frame that outlived its deadline (frames(), readFrame()): the reason, and every later call refuses with it. The
    // render thread may still be in that frame, holding this state, the window, the render control and the device, so
    // close leaks them all with the thread instead of joining it (a forever wait is what the deadline replaces).
    QString wedged;
    QAtomicPointer<const char> step; // the frame's step (render thread), named in a wedged host's reason
    qint64 frames = 0;
    QString backend;
    QString deviceName;
    QString primeNote;
    quint64 guiThread = 0;
    quint64 renderThread = 0;
    QJsonObject deviceFacts;
    QJsonObject closeRecord;
    qint64 readbacks = 0;
    // N3.6, the loss (written by the GUI thread between frames, read by the render thread while the GUI thread waits).
    bool forceLoss = false;        // the harness's entry: the next frame takes the lost path
    bool swapDevice = true;        // false: the rebuild keeps the device (the control of setGraphicsDevice's effect)
    // Render thread (the GUI thread waiting), read by stateJson between frames.
    bool recovering = false;       // inside recover(): sceneGraphInvalidated is the loss's
    bool reallyLost = false;       // the QRhi reported the loss (a forced loss leaves the device alive)
    // Audit 11 M2: the loss's replacement device could not be made. Qt's QRhi is gone and the device it ran on is never
    // handed to Qt again: the next frame retries the replacement (recover), as Qt retries its QRhi at its next frame.
    bool replacementPending = false;
    quint64 qrhiDeviceBefore = 0;  // the VkDevice the lost QRhi ran on (the retry's record)
    std::unique_ptr<VulkanDevice> lostDevice;
    QJsonObject loss;              // the loss being recovered
    bool lossListed = false;       // `loss` is losses' last entry already (a retried replacement updates it)
    QJsonArray losses;

    QSizeF logicalSize() const { return QSizeF(width / dpr, height / dpr); }

    // GUI thread, before the first initialize(). On OpenGL a QRhi needs a surface to be current on, which is a hidden
    // QWindow on Windows and X11. Qt's threaded loop makes it on the GUI thread (QSGThreadedRenderLoop::handleExposure),
    // but a render control makes its own where initialize() runs: here, the render thread. Windows then tells that
    // thread about a display change too, Qt removes and deletes the QScreen there, and every GUI-thread slot of
    // screenRemoved gets a dead pointer: heap corruption at a display loss (R-293). So the host makes it and lends it.
    void createFallbackSurface()
    {
#if QT_CONFIG(opengl)
        if (QQuickWindow::graphicsApi() == QSGRendererInterface::OpenGL)
            fallbackSurface = QRhiGles2InitParams::newFallbackSurface(window->requestedFormat());
#endif
    }
    // The render control deletes the surface it holds with its QRhi (resetRhi), on whichever thread that runs: it holds
    // the host's only while a QRhi is being made on it. The QRhi keeps its own pointer.
    void lendFallbackSurface()
    {
        if (fallbackSurface)
            QQuickRenderControlPrivate::get(control)->offscreenSurface = fallbackSurface;
    }
    void withdrawFallbackSurface()
    {
        QQuickRenderControlPrivate *d = QQuickRenderControlPrivate::get(control);
        if (fallbackSurface && d->offscreenSurface == fallbackSurface)
            d->offscreenSurface = nullptr;
    }
    // initialize() on the host's surface, on the render thread.
    bool initializeControl()
    {
        lendFallbackSurface();
        const bool made = control->initialize();
        withdrawFallbackSurface();
        return made;
    }

    // N3.6, render thread, inside recover()'s invalidation (the old QRhi alive, the GUI thread waiting): what Qt's
    // threaded loop does through WindowRecord's slot, here from the hidden host's own sceneGraphInvalidated slot on the
    // same thread: a new device given to the window before its next QRhi (setGraphicsDevice from that slot is the
    // threading this settles: the store is on the render thread, read there by initialize()).
    void onInvalidated()
    {
        if (!recovering)
            return; // an ordinary invalidation (the close, the harness's invalidateSceneGraph)
        loss.insert(QStringLiteral("invalidated_thread"), QString::number(currentThreadNumber()));
        loss.insert(QStringLiteral("invalidated_on_render_thread"), currentThreadNumber() == renderThread);
        loss.insert(QStringLiteral("invalidated_on_gui_thread"), onGuiThread());
        if (!device)
            return; // OpenGL: Qt's new context is the rebuild
        if (!swapDevice) {
            loss.insert(QStringLiteral("device_swapped"), false);
            return;
        }
#ifdef Q_OS_LINUX
        if (replaceDevice(window, reallyLost, &device, &lostDevice, &loss, admission))
#else
        if (replaceDevice(window, reallyLost, &device, &lostDevice, &loss))
#endif
            deviceFacts = deviceFactsJson(*device);
        else
            replacementPending = true; // M2: retried at the next frame
    }

    // The loss record: appended once, then kept up to date (a retried replacement).
    void listLoss()
    {
        if (lossListed) {
            replaceLast(&losses, loss);
        } else {
            losses.append(loss);
            lossListed = true;
        }
    }

    // N3.6, render thread, outside any frame (the GUI thread waiting): the lost path. Qt's threaded loop's teardown
    // (the scene graph invalidated with its QRhi alive, then the QRhi destroyed), the lost device destroyed, then Qt's
    // QRhi made again on the window's device (the new one) and Qt Quick's target with it. Every core object comes back
    // from its owner at the next sync (the frame driver's at its next edge; the items' nodes; textures through the lost
    // edge). False with `error` when Qt's QRhi could not be made again (the host is then closed for rendering), or when no
    // new device could be made (M2: the next frame retries; the host stays open).
    //
    // Audit 11 L1: every core wrapper on the old QRhi is retired by its invalidation (core_wrappers_live_after_invalidation:
    // the count rhi_owned.h keeps, read while that QRhi still lives; zero, or a wrapper would outlive its QRhi).
    bool recover(const QString &reason, QString *error)
    {
        QRhi *rhi = control->rhi();
        if (!replacementPending) {
            reallyLost = rhi && rhi->isDeviceLost();
            loss = QJsonObject();
            lossListed = false;
            loss.insert(QStringLiteral("reason"), reason);
            loss.insert(QStringLiteral("qrhi_lost"), reallyLost);
            loss.insert(QStringLiteral("backend"), backend);
            loss.insert(QStringLiteral("frame"), frames);
            qrhiDeviceBefore = qrhiDevice(rhi);
            loss.insert(QStringLiteral("core_wrappers_live_before"), rhiOwnedLive(rhi));
            recovering = true;
            window->setRenderTarget(QQuickRenderTarget());
            target.reset();               // Qt Quick's target is the host's, on the old QRhi
            control->invalidate();        // sceneGraphInvalidated: the frame driver releases, the nodes go, onInvalidated
            loss.insert(QStringLiteral("core_wrappers_live_after_invalidation"), rhiOwnedLive(rhi));
            QQuickRenderControlPrivate::get(control)->resetRhi(window->graphicsConfiguration()); // Qt's QRhi goes
            recovering = false;
        } else {
            // M2, a frame after a failed replacement: Qt's QRhi went with the loss; the replacement is tried again here,
            // before Qt's QRhi is made again (the frame Qt would retry its QRhi at).
            replacementPending = false;
            loss.insert(QStringLiteral("retried_at_frame"), frames);
#ifdef Q_OS_LINUX
            if (replaceDevice(window, reallyLost, &device, &lostDevice, &loss, admission))
#else
            if (replaceDevice(window, reallyLost, &device, &lostDevice, &loss))
#endif
                deviceFacts = deviceFactsJson(*device);
            else
                replacementPending = true;
        }
        if (lostDevice) {
            loss.insert(QStringLiteral("lost_device_teardown"), stringsJson(lostDevice->destroy()));
            lostDevice.reset();
        }
        loss.insert(QStringLiteral("replacement_pending"), replacementPending);
        if (replacementPending) {
            listLoss();
            *error = QStringLiteral("no new device after the loss (%1): %2; the next frame tries again")
                         .arg(reason, loss.value(QStringLiteral("error")).toString());
            return false;
        }
        if (!initializeControl()) {
            initialized = false;
            loss.insert(QStringLiteral("error"), QStringLiteral("QQuickRenderControl::initialize failed after the "
                                                                "loss"));
            listLoss();
            *error = QStringLiteral("the hidden host's QRhi could not be made again after the loss (%1)").arg(reason);
            return false;
        }
        QRhi *fresh = control->rhi();
        const quint64 after = qrhiDevice(fresh);
        loss.insert(QStringLiteral("qrhi_device_before"), QString::number(qrhiDeviceBefore));
        loss.insert(QStringLiteral("qrhi_device"), QString::number(after));
        loss.insert(QStringLiteral("rebuilt_on_new_device"), device && after != 0 && after != qrhiDeviceBefore
                                                              && after == device->device());
        loss.insert(QStringLiteral("qrhi_recreated"), true);
        QString failure;
        if (!createColorTarget(fresh, QSize(width, height), QByteArrayLiteral("srpss hidden host Qt Quick target"),
                               &target, &failure, true)) {
            initialized = false;
            loss.insert(QStringLiteral("error"), failure);
            listLoss();
            *error = failure;
            return false;
        }
        primeNote = primeForLoadOutsideFrame(fresh, target.texture.get()); // rule C, at creation
        applyRenderTarget();
        listLoss();
        return true;
    }
    // Render thread (the GUI thread waiting): Qt Quick's target with the device pixel ratio it renders at.
    void applyRenderTarget()
    {
        QQuickRenderTarget quickTarget = QQuickRenderTarget::fromRhiRenderTarget(target.renderTarget.get());
        quickTarget.setDevicePixelRatio(dpr);
        window->setRenderTarget(quickTarget);
    }
    // GUI thread: the scene's logical size.
    void applyLogicalSize()
    {
        const QSizeF logical = logicalSize();
        window->setGeometry(0, 0, int(std::lround(logical.width())), int(std::lround(logical.height())));
        window->contentItem()->setSize(logical);
        if (content)
            content->setSize(logical);
    }
};

HiddenHost::HiddenHost() : m_state(new State) {}

HiddenHost::~HiddenHost()
{
    close();
    if (!m_state->wedged.isEmpty())
        (void)m_state.release(); // the render thread's frame still holds it (close's record says what was leaked)
}

namespace {
bool refusedWedged(const QString &wedged, QString *error)
{
    if (wedged.isEmpty())
        return false;
    *error = QStringLiteral("the hidden host is wedged: %1").arg(wedged);
    return true;
}
} // namespace

std::unique_ptr<HiddenHost> HiddenHost::create(int width, int height, bool threaded, double dpr, QString *error,
                                               bool timestamps)
{
    if (width < 1 || height < 1) {
        *error = QStringLiteral("a hidden host has a size");
        return {};
    }
    if (!(dpr >= 0.25 && dpr <= 8.0)) {
        *error = QStringLiteral("a hidden host's device pixel ratio is 0.25 to 8");
        return {};
    }
    std::unique_ptr<HiddenHost> host(new HiddenHost);
    State &s = *host->m_state;
    s.width = width;
    s.height = height;
    s.dpr = dpr;
    s.guiThread = currentThreadNumber();
    s.control = new QQuickRenderControl;
    s.window = new QQuickWindow(s.control); // never shown
    // 8.3: Qt Quick clears its target to the window's colour at every frame; transparent, so a frame's alpha is what
    // its items drew, as the first frame's always was (QQuickWindow's default is opaque white).
    s.window->setColor(Qt::transparent);
    s.applyLogicalSize();
    s.timestamps = timestamps;
    if (timestamps) {
        // Read by Qt's QRhi creation at initialize() (and kept by the device's own configuration below).
        QQuickGraphicsConfiguration config = s.window->graphicsConfiguration();
        config.setTimestamps(true);
        s.window->setGraphicsConfiguration(config);
    }
    if (onVulkan()) {
#ifdef Q_OS_LINUX
        if (!admitLinuxVulkanGraphics(&s.admission, error)) {
            host->close();
            return {};
        }
        s.device = takeKeptDevice(s.admission); // ABI 88, as a window's
        if (!s.device)
            s.device = VulkanDevice::create(s.admission, error);
#else
        s.device = takeKeptDevice();
        if (!s.device)
            s.device = VulkanDevice::create(error);
#endif
        if (!s.device) {
            host->close();
            return {};
        }
        s.device->applyTo(s.window);
        s.deviceFacts = deviceFactsJson(*s.device);
    }
    s.createFallbackSurface();
    // N3.6: the lost path's device replacement, from the scene graph's invalidation on the render thread (direct).
    State *state = &s; // the state outlives the window (close() deletes the window first)
    QObject::connect(s.window, &QQuickWindow::sceneGraphInvalidated, s.window, [state]() { state->onInvalidated(); },
                     Qt::DirectConnection);
    s.thread.reset(new RenderThread(threaded));
    if (threaded)
        s.control->prepareThread(s.thread->thread());
    s.source = std::make_shared<ControlFrameSource>(s.control);
    QString failure;
    s.thread->run([&s, &failure]() {
        s.renderThread = currentThreadNumber();
        if (!s.initializeControl()) {
            failure = QStringLiteral("QQuickRenderControl::initialize failed");
            return;
        }
        s.initialized = true;
        QRhi *rhi = s.control->rhi();
        s.backend = QString::fromLatin1(rhi->backendName());
        s.deviceName = QString::fromUtf8(rhi->driverInfo().deviceName);
        // With a depth-stencil buffer: Qt Quick draws its opaque items front to back against it and clips with the
        // stencil (N2.4 build round 1: without one an opaque item vanished under its opaque parent on every backend).
        if (!createColorTarget(rhi, QSize(s.width, s.height), QByteArrayLiteral("srpss hidden host Qt Quick target"),
                               &s.target, &failure, true))
            return;
        s.primeNote = primeForLoadOutsideFrame(rhi, s.target.texture.get()); // rule C, at creation
        s.applyRenderTarget();
    });
    if (!failure.isEmpty()) {
        *error = failure;
        host->close();
        return {};
    }
    if (!host->attach(error)) {
        host->close();
        return {};
    }
    return host;
}

bool HiddenHost::attach(QString *error)
{
    State &s = *m_state;
    if (refusedWedged(s.wedged, error))
        return false;
    if (s.closed || !s.initialized) {
        *error = QStringLiteral("the hidden host is closed");
        return false;
    }
    if (m_driver) {
        *error = QStringLiteral("the host is attached already");
        return false;
    }
    m_driver = std::make_shared<FrameDriver>(s.source);
    m_driver->connectTo(s.window);
    ++m_attachments;
    return true;
}

bool HiddenHost::detach(QString *error)
{
    State &s = *m_state;
    if (refusedWedged(s.wedged, error))
        return false;
    if (!m_driver) {
        *error = QStringLiteral("the host is not attached");
        return false;
    }
    const std::shared_ptr<FrameDriver> driver = m_driver;
    driver->requestDetach();
    // The hidden host owns its render thread: the release runs there now, outside any frame.
    s.thread->run([&s, driver]() { driver->releaseOutsideFrame(s.control->rhi(), QStringLiteral("detached")); });
    m_lastDriver = driver;
    m_driver.reset();
    return true;
}

bool HiddenHost::detachAtFrameEdge(QString *error)
{
    if (refusedWedged(m_state->wedged, error))
        return false;
    if (!m_driver) {
        *error = QStringLiteral("the host is not attached");
        return false;
    }
    m_driver->requestDetach(); // released and disconnected by its next beforeRendering, inside that frame
    m_lastDriver = m_driver;
    m_driver.reset();
    return true;
}

bool HiddenHost::setContent(QQuickItem *item, QString *error)
{
    State &s = *m_state;
    if (refusedWedged(s.wedged, error))
        return false;
    if (s.closed) {
        *error = QStringLiteral("the hidden host is closed");
        return false;
    }
    if (s.content)
        s.content->setParentItem(nullptr);
    s.content = item;
    if (item) {
        item->setParentItem(s.window->contentItem());
        item->setSize(s.logicalSize());
    }
    return true;
}

bool HiddenHost::setDevicePixelRatio(double dpr, QString *error)
{
    State &s = *m_state;
    if (refusedWedged(s.wedged, error))
        return false;
    if (s.closed || !s.initialized) {
        *error = QStringLiteral("the hidden host is closed");
        return false;
    }
    if (!(dpr >= 0.25 && dpr <= 8.0)) {
        *error = QStringLiteral("a hidden host's device pixel ratio is 0.25 to 8");
        return false;
    }
    s.dpr = dpr;
    s.applyLogicalSize();                       // the GUI thread
    s.thread->run([&s]() { s.applyRenderTarget(); });
    return true;
}

bool HiddenHost::frames(int count, QString *error, int deadlineMs)
{
    return renderFrames(count, nullptr, error, deadlineMs);
}

bool HiddenHost::invalidateSceneGraph(QString *error)
{
    State &s = *m_state;
    if (refusedWedged(s.wedged, error))
        return false;
    if (s.closed || !s.initialized) {
        *error = QStringLiteral("the hidden host is closed or uninitialised");
        return false;
    }
    if (!s.sceneGraphInvalidated) {
        s.thread->run([&s]() {
            s.window->setRenderTarget(QQuickRenderTarget());
            s.target.reset();
            s.control->invalidate(); // actual sceneGraphInvalidated signal, not a direct driver release
        });
        s.sceneGraphInvalidated = true;
    }
    return true;
}

bool HiddenHost::readFrame(QuickReadback *out, QString *error, int deadlineMs)
{
    return renderFrames(1, out, error, deadlineMs);
}

bool HiddenHost::forceDeviceLoss(bool swapDevice, QString *error)
{
    State &s = *m_state;
    if (refusedWedged(s.wedged, error))
        return false;
    if (s.closed || !s.initialized || s.sceneGraphInvalidated) {
        *error = QStringLiteral("the hidden host is closed, uninitialised or invalidated");
        return false;
    }
    if (!s.device && !swapDevice) {
        *error = QStringLiteral("keeping the device is a Vulkan control: this host has no device of the module's");
        return false;
    }
    s.forceLoss = true;
    s.swapDevice = swapDevice;
    return true;
}

bool HiddenHost::injectDeviceLoss(bool sticky, QString *error)
{
    State &s = *m_state;
    if (refusedWedged(s.wedged, error))
        return false;
    if (s.closed || !s.initialized || s.sceneGraphInvalidated) {
        *error = QStringLiteral("the hidden host is closed, uninitialised or invalidated");
        return false;
    }
    if (!s.device) {
        *error = QStringLiteral("a submit that reports the device lost is Vulkan's: this host has no device of the "
                                "module's");
        return false;
    }
    s.swapDevice = true;
    // Between frames (the render thread idle): Qt's queue answers its next submit (every one, sticky) with the loss.
    return injectSubmitLoss(s.device->device(), s.device->family(), sticky, error);
}

bool HiddenHost::renderFrames(int count, QuickReadback *readLast, QString *error, int deadlineMs)
{
    State &s = *m_state;
    if (refusedWedged(s.wedged, error))
        return false;
    if (s.sceneGraphInvalidated) {
        *error = QStringLiteral("the hidden host's scene graph was invalidated; close it before rendering again");
        return false;
    }
    if (s.closed || !s.initialized) {
        *error = QStringLiteral("the hidden host is closed");
        return false;
    }
    const std::shared_ptr<FrameDriver> driver = m_driver;
    for (int i = 0; i < count; ++i) {
        s.control->polishItems(); // the calling (GUI) thread
        // The frame's results on the heap: a frame that outlives its deadline writes them after the caller has gone.
        struct FrameResult
        {
            bool ok = true;
            QString lostError;
            QuickReadback read;
        };
        const std::shared_ptr<FrameResult> frame = std::make_shared<FrameResult>();
        const bool read = readLast && i == count - 1;
        s.step.storeRelease(nullptr); // "the queue" until the render thread takes the frame
        // The state by its heap address (never the caller's reference): leaked with the thread when the frame outlives
        // its deadline (close).
        const bool finished = s.thread->runWithin([&s = *m_state, frame, driver, read]() {
            bool &ok = frame->ok;
            QString &lostError = frame->lostError;
            s.step.storeRelease("the lost path's check or a rebuild");
            // N3.6, the lost path, outside any frame: the harness's forced loss, or a QRhi that reported its device lost
            // (the last frame's end, or this frame's begin below), or a replacement device still to be made (M2).
            QRhi *previous = s.control->rhi();
            if (s.replacementPending || s.forceLoss || (previous && previous->isDeviceLost())) {
                const bool forced = s.forceLoss;
                s.forceLoss = false;
                if (!s.recover(forced ? QStringLiteral("forced") : QStringLiteral("lost"), &lostError)) {
                    ok = false;
                    return;
                }
            }
            s.step.storeRelease("beginFrame");
            s.control->beginFrame();
            QRhi *begun = s.control->rhi();
            if (begun && !begun->isRecordingFrame() && begun->isDeviceLost()) {
                // Lost in beginFrame (QQuickRenderControl records nothing then): rebuilt, and the frame begun again once.
                if (!s.recover(QStringLiteral("lost in beginFrame"), &lostError)) {
                    ok = false;
                    return;
                }
                s.control->beginFrame();
            }
            QRhiCommandBuffer *cb = s.control->commandBuffer();
            if (!cb || !s.control->rhi() || !s.control->rhi()->isRecordingFrame()) {
                ok = false;
                return;
            }
            s.step.storeRelease("sync");
            s.control->sync();   // the GUI thread is blocked here, as with Qt's threaded render loop
            // Qt Quick's target does not keep its contents (8.3), so QRhi begins Qt Quick's pass on it from UNDEFINED
            // with no external dependency (defect B): on Vulkan its transition is ordered after the previous frame's
            // store here, every frame, before that pass (targets.h primeColorForClear); elsewhere nothing.
            primeColorForClear(s.control->rhi(), s.control->commandBuffer(), s.target.texture.get());
            s.step.storeRelease("render");
            s.control->render(); // emits beforeRendering: the frame driver records here
            QRhi *rhi = s.control->rhi();
            QRhiReadbackResult result;
            if (read) {
                // Qt Quick's target at the end of its pass, in this frame (outside any pass).
                QRhiResourceUpdateBatch *batch = rhi->nextResourceUpdateBatch();
                batch->readBackTexture(QRhiReadbackDescription(s.target.texture.get()), &result);
                cb->resourceUpdate(batch);
            }
            s.step.storeRelease("endFrame");
            s.control->endFrame(); // an offscreen frame: Vulkan's waits for the GPU, readbacks complete
            // A probe readback recorded in this frame completes now, outside the frame (QRhi::finish).
            s.step.storeRelease("finish");
            if (read || (driver && driver->readbackPending()))
                rhi->finish();
            // R-223: QRhi's OpenGL offscreen frame only flushes, and QRhi::finish() outside a frame waits for nothing
            // either (measured on the fe718e59 module: no timer result in 1200 4K records), so with nothing throttling
            // the hidden host the CPU ran ahead of the GPU without bound (timer results 12 to 220 frames late, a timer
            // ring that never came free: "a GPU time about one frame in twenty" since N2.6). The host waits for its
            // OpenGL frame itself, so its frame is synchronous on every backend, as Vulkan's offscreen frame already was.
            if (rhi->backend() == QRhi::OpenGLES2 && rhi->makeThreadLocalNativeContextCurrent()) {
                if (QOpenGLContext *context = QOpenGLContext::currentContext())
                    context->functions()->glFinish();
            }
            // R-282 (plan 13.1): this frame or an earlier one sampled the last of what its nodes retired (a capture's
            // items deleted at its sync), so those job outputs go now, outside the frame and after QRhi::finish: the end
            // of an offscreen frame leaves the frames before it to complete on their own (23 Dec, the validation layer:
            // a picture was destroyed while the frame before was still the GPU's). A hidden host renders only when
            // asked: requestFrame's update() never reaches it, and its retire list would wait for frames that never
            // came, holding a destruction barrier (the Studio's preset tiles at the Studio's close).
            if (const std::shared_ptr<WindowSurfaces> registry = WindowSurfaces::existing(s.window)) {
                if (registry->retiring()) {
                    rhi->finish();
                    registry->releaseAllRetired();
                }
            }
            if (read) {
                frame->read.rgba = result.data;
                frame->read.width = result.pixelSize.width();
                frame->read.height = result.pixelSize.height();
                frame->read.yUpInFramebuffer = rhi->isYUpInFramebuffer();
                frame->read.frame = s.frames + 1;
                // Rule C: the readback left the target in a transfer layout. Its next pass clears it (a Qt Quick
                // target, 8.3), which any layout allows; the prime stays as the load's layout, harmless before a clear.
                frame->read.prime = primeForLoadOutsideFrame(rhi, s.target.texture.get());
            }
            s.step.storeRelease("done");
        }, deadlineMs);
        if (!finished) {
            const char *step = s.step.loadAcquire();
            s.wedged = QStringLiteral("frame %1 did not finish within %2 s (the render thread in %3); close it: its render "
                                      "thread, window, render control and device are leaked")
                           .arg(s.frames + 1)
                           .arg(deadlineMs / 1000.0)
                           .arg(QString::fromLatin1(step ? step : "the queue"));
            *error = QStringLiteral("the hidden host is wedged: %1").arg(s.wedged);
            return false;
        }
        if (!frame->ok) {
            *error = frame->lostError.isEmpty()
                ? QStringLiteral("QQuickRenderControl::beginFrame failed at frame %1").arg(s.frames)
                : frame->lostError;
            return false;
        }
        ++s.frames;
        if (read) {
            *readLast = std::move(frame->read);
            ++s.readbacks;
            if (readLast->rgba.isEmpty()) {
                *error = QStringLiteral("Qt Quick's target was not read back at frame %1").arg(s.frames);
                return false;
            }
        }
    }
    return true;
}

QJsonObject HiddenHost::close()
{
    State &s = *m_state;
    if (s.closed)
        return s.closeRecord;
    s.closed = true;
    QJsonArray steps;
    if (s.content) {
        s.content->setParentItem(nullptr); // the caller's item survives the window
        s.content = nullptr;
        steps.append(QStringLiteral("content handed back"));
    }
    const std::shared_ptr<FrameDriver> driver = m_driver;
    if (driver)
        driver->requestDetach();
    if (!s.wedged.isEmpty()) {
        // The render thread may still be in the frame that outlived its deadline: nothing it holds is freed or joined.
        (void)s.thread.release();
        if (driver) {
            m_lastDriver = driver;
            m_driver.reset();
        }
        steps.append(QStringLiteral("wedged: render thread, window, render control and device leaked"));
        s.closeRecord.insert(QStringLiteral("wedged"), s.wedged);
        s.closeRecord.insert(QStringLiteral("steps"), steps);
        return s.closeRecord;
    }
    QThread *guiThread = QCoreApplication::instance() ? QCoreApplication::instance()->thread() : nullptr;
    if (s.thread) {
        s.thread->run([&s, driver, guiThread]() {
            if (s.initialized) {
                QRhi *rhi = s.control->rhi();
                if (driver)
                    driver->releaseOutsideFrame(rhi, QStringLiteral("hidden host closed"));
                s.window->setRenderTarget(QQuickRenderTarget());
                s.target.reset();
                if (!s.sceneGraphInvalidated)
                    s.control->invalidate(); // sceneGraphInvalidated: anything still connected releases now
                // Audit 11 L1: nothing of the core's outlives its QRhi (read while the QRhi still lives).
                s.closeRecord.insert(QStringLiteral("core_wrappers_live_after_invalidation"), rhiOwnedLive(rhi));
                // OpenGL: the QRhi's context is affine to this render thread, which quits next, and the render control
                // (with its QRhi) is deleted on the GUI thread: hand the context back first (native/spike_p1's order).
                if (rhi && guiThread && rhi->backend() == QRhi::OpenGLES2) {
                    const auto *handles = static_cast<const QRhiGles2NativeHandles *>(rhi->nativeHandles());
                    if (handles && handles->context) {
                        handles->context->doneCurrent();
                        if (handles->context->thread() != guiThread)
                            handles->context->moveToThread(guiThread);
                    }
                }
            }
        });
        steps.append(QStringLiteral("driver released and scene graph invalidated on the render thread"));
        s.thread.reset();
        steps.append(QStringLiteral("render thread quit"));
    }
    if (driver) {
        m_lastDriver = driver;
        m_driver.reset();
    }
    delete s.control; // Qt's QRhi on this window goes with it
    s.control = nullptr;
    steps.append(QStringLiteral("render control deleted (Qt's QRhi)"));
    delete s.fallbackSurface; // after the QRhi that was current on it, on the thread that made it
    s.fallbackSurface = nullptr;
    delete s.window;
    s.window = nullptr;
    steps.append(QStringLiteral("window deleted"));
    QJsonArray deviceSteps;
    if (s.lostDevice) { // N3.6: only when a rebuild failed between the invalidation and Qt's new QRhi
        for (const QString &step : s.lostDevice->destroy())
            deviceSteps.append(step);
        s.lostDevice.reset();
        steps.append(QStringLiteral("lost device destroyed"));
    }
    if (s.device) {
        // ABI 88, the product: a Studio preview's device rests as a window's does (keepWindowDevice).
        QStringList ended;
        const bool kept = keepWindowDevice(&s.device, &ended);
        if (!kept) {
            ended += s.device->destroy();
            s.device.reset();
        }
        for (const QString &step : std::as_const(ended))
            deviceSteps.append(step);
        steps.append(kept ? QStringLiteral("device kept") : QStringLiteral("device destroyed"));
    }
    s.closeRecord.insert(QStringLiteral("steps"), steps);
    s.closeRecord.insert(QStringLiteral("device_teardown"), deviceSteps);
    return s.closeRecord;
}

QJsonObject HiddenHost::stateJson() const
{
    const State &s = *m_state;
    QJsonObject o = Host::stateJson();
    o.insert(QStringLiteral("size"), QJsonArray { s.width, s.height });
    o.insert(QStringLiteral("dpr"), s.dpr);
    o.insert(QStringLiteral("qrhi_timestamps"), s.timestamps);
    o.insert(QStringLiteral("logical_size"), QJsonArray { s.logicalSize().width(), s.logicalSize().height() });
    o.insert(QStringLiteral("effective_dpr"), s.window ? double(s.window->effectiveDevicePixelRatio()) : 0.0);
    o.insert(QStringLiteral("quick_readbacks"), s.readbacks);
    o.insert(QStringLiteral("threaded"), s.thread ? s.thread->threaded() : false);
    o.insert(QStringLiteral("initialized"), s.initialized);
    o.insert(QStringLiteral("closed"), s.closed);
    o.insert(QStringLiteral("wedged"), s.wedged.isEmpty() ? QJsonValue() : QJsonValue(s.wedged));
    o.insert(QStringLiteral("frames"), s.frames);
    o.insert(QStringLiteral("backend"), s.backend);
    o.insert(QStringLiteral("device_name"), s.deviceName);
    o.insert(QStringLiteral("quick_target_prime"), s.primeNote);
    o.insert(QStringLiteral("host_gui_thread"), QString::number(s.guiThread));
    o.insert(QStringLiteral("render_thread"), QString::number(s.renderThread));
    o.insert(QStringLiteral("device"), withLiveUpscalers(s.deviceFacts));
    o.insert(QStringLiteral("device_alive"), s.device != nullptr);
    o.insert(QStringLiteral("lost_device_alive"), s.lostDevice != nullptr);
    o.insert(QStringLiteral("device_losses"), s.losses);
    o.insert(QStringLiteral("loss_forced_pending"), s.forceLoss);
    o.insert(QStringLiteral("replacement_pending"), s.replacementPending);
    o.insert(QStringLiteral("device_lost_marked"), s.device ? s.device->lost() : false);
#ifdef Q_OS_LINUX
    if (s.admission.instance) {
        o.insert(QStringLiteral("linux_admission"), QJsonObject {
            {QStringLiteral("kind"), QStringLiteral("graphics_only")}, {QStringLiteral("valid"), s.admission.valid},
            {QStringLiteral("instance"), QString::number(s.admission.instance)},
            {QStringLiteral("physical_device"), QString::number(s.admission.physicalDevice)},
            {QStringLiteral("family"), qint64(s.admission.family)}, {QStringLiteral("qpa"), s.admission.qpa},
            {QStringLiteral("surface"), QString::number(s.admission.surface)},
            {QStringLiteral("generation"), QString::number(s.admission.generation)} });
    }
#endif
    o.insert(QStringLiteral("vulkan_live_devices"), vulkanLiveDevices());
    o.insert(QStringLiteral("core_wrappers_live"), (s.control && s.control->rhi()) ? rhiOwnedLive(s.control->rhi()) : 0);
    o.insert(QStringLiteral("has_content"), !s.content.isNull());
    o.insert(QStringLiteral("close"), s.closeRecord);
    return o;
}

} // namespace srpss_core
