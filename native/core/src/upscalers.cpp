// The upscalers (19 Dec 2026): see upscalers.h and Docs/Guides/Upscalers_DLSS_FSR.md.
#include "upscalers.h"

#include "frame_work.h"
#include "harness_switches.h"
#include "upscaler_libraries.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QDir>
#include <QtCore/QFileInfo>
#include <QtCore/QJsonArray>
#include <QtCore/QStandardPaths>

#include <vulkan/vulkan.h>

#include <QtCore/QElapsedTimer>
#include <QtCore/QList>
#include <QtCore/QAtomicInteger>
#include <QtCore/QHash>
#include <QtCore/QMetaObject>
#include <QtCore/QMutex>
#include <QtCore/QThread>
#include <QtCore/QDeadlineTimer>
#include <QtCore/QWaitCondition>

#include <math.h>

#include <algorithm>
#include <array>
#include <utility>

namespace srpss_core {

namespace {

#if defined(SRPSS_HAS_DLSS)

QByteArrayList names(const SrpssNgxNames &list)
{
    QByteArrayList out;
    for (int i = 0; i < list.count && i < SRPSS_NGX_MAX_NAMES; ++i)
        out.append(QByteArray(list.names[i]));
    return out;
}

#endif

} // namespace

QByteArrayList upscalerInstanceExtensions()
{
#if defined(SRPSS_HAS_DLSS)
    const Bridge &b = bridge();
    SrpssNgxNames list = {};
    if (b.instanceExtensions && b.instanceExtensions(WidePath { ngxDataPath() }.text, &list))
        return names(list);
#endif
    return {};
}

namespace {
constexpr quint32 kNvidia = 0x10DEu;
QAtomicInteger<int> g_deviceExtensionQuestions { 0 }; // NGX's answers so far (upscale_state): one a physical device

#if defined(SRPSS_HAS_DLSS)
// NGX's own question, on whichever thread; the process's NGX lock is held (upscalers.h: NGX is not thread safe).
QByteArrayList askDeviceExtensions(quint64 instance, quint64 physicalDevice)
{
    QByteArrayList answer;
    const Bridge &b = bridge();
    if (b.deviceExtensions) {
        SrpssNgxNames list = {};
        UpscaleCallScope calls(UpscaleMethod::Dlss, false);
        if (b.deviceExtensions(reinterpret_cast<void *>(quintptr(instance)),
                               reinterpret_cast<void *>(quintptr(physicalDevice)), WidePath { ngxDataPath() }.text, &list))
            answer = names(list);
    }
    g_deviceExtensionQuestions.fetchAndAddRelease(1);
    return answer;
}

class DeviceExtensionThread final : public QThread
{
public:
    DeviceExtensionThread(quint64 instance, quint64 physicalDevice)
        : physical(physicalDevice), m_instance(instance)
    {
        setObjectName(QStringLiteral("srpss-core-ngx-extensions"));
    }

    const quint64 physical;
    bool answered = false;  // with `answer`: read once the thread has ended
    QByteArrayList answer;

protected:
    void run() override
    {
        answer = askDeviceExtensions(m_instance, physical);
        answered = true;
    }

private:
    quint64 m_instance;
};

QMutex &g_extensionsMutex = *new QMutex;  // the two below; held while a caller waits for the answer
DeviceExtensionThread *g_extensionsThread = nullptr;
QHash<quint64, QByteArrayList> &g_extensions = *new QHash<quint64, QByteArrayList>; // physical device -> NGX's answer

// Under g_extensionsMutex: the running question ended, its answer kept.
void takeExtensionAnswerLocked()
{
    if (!g_extensionsThread)
        return;
    g_extensionsThread->wait();
    if (g_extensionsThread->answered)
        g_extensions.insert(g_extensionsThread->physical, g_extensionsThread->answer);
    delete g_extensionsThread;
    g_extensionsThread = nullptr;
}
#endif
} // namespace

void upscalerAskDevice(quint64 instance, quint64 physicalDevice, quint32 vendorId)
{
#if defined(SRPSS_HAS_DLSS)
    if (vendorId != kNvidia)
        return;
    QMutexLocker lock(&g_extensionsMutex);
    if (g_extensionsThread || g_extensions.contains(physicalDevice))
        return;
    g_extensionsThread = new DeviceExtensionThread(instance, physicalDevice);
    g_extensionsThread->start(); // not low: the first window waits for whatever is left of it
#else
    Q_UNUSED(instance) Q_UNUSED(physicalDevice) Q_UNUSED(vendorId)
#endif
}

QByteArrayList upscalerDeviceExtensions(quint64 instance, quint64 physicalDevice, quint32 vendorId)
{
#if defined(SRPSS_HAS_DLSS)
    if (vendorId != kNvidia)
        return {};
    QMutexLocker lock(&g_extensionsMutex);
    takeExtensionAnswerLocked();
    auto it = g_extensions.constFind(physicalDevice);
    if (it == g_extensions.cend()) // another device than the one asked about ahead
        it = g_extensions.insert(physicalDevice, askDeviceExtensions(instance, physicalDevice));
    return *it;
#else
    Q_UNUSED(instance) Q_UNUSED(physicalDevice) Q_UNUSED(vendorId)
    return {};
#endif
}

void upscalerForgetDevices()
{
#if defined(SRPSS_HAS_DLSS)
    QMutexLocker lock(&g_extensionsMutex);
    takeExtensionAnswerLocked();
    g_extensions.clear();
#endif
}

namespace {
// P3/P4: NGX is not thread safe (the SDK guide 5.2.4) and FFX's loader keeps process state, so each method's calls run
// under its own process lock (UpscaleCallScope).
QMutex *const g_upscaleCalls = new QMutex[kUpscaleMethodCount];
QMutex &g_driverTurn = *new QMutex;                // UpscaleDriverScope's: taken before NGX's, never after it
QAtomicInteger<qint64> g_upscaleLifted { 0 };
QAtomicInteger<qint64> g_upscaleEvaluated { 0 };
QAtomicInteger<qint64> g_upscaleMade { 0 };        // ABI 89: features and contexts made
QAtomicInt g_dlssModelAsked { 0 };                // ABI 97: the last feature's model as asked, by its number
QAtomicInt g_dlssModelRuns { 0 };                 // and the letter of the one the library says it runs
QAtomicInteger<qint64> g_upscaleRefusals { 0 };
QAtomicInteger<quint64> g_upscaleViewObjects[kUpscaleViews]; // ABI 91: noteUpscaleView's
QAtomicInteger<int> g_upscaleViewSameImage[kUpscaleViews];
QMutex &g_refusedMutex = *new QMutex;
QJsonArray &g_refused = *new QJsonArray;           // under g_refusedMutex: the last kUpscaleRefusalsKept, the newest last

#if defined(SRPSS_HAS_FSR)
// P4: FFX's loader, loaded once from the module's folder and kept for the process (its contexts live in it).
struct Ffx
{
    void *loader = nullptr;
    ffxFunctions f = {};
    QString why;
};
const Ffx &ffx()
{
    static const Ffx loaded = [] {
        Ffx x;
        x.loader = openFfxLoader(coreModuleDir(), &x.f, &x.why);
        if (x.loader && (!x.f.CreateContext || !x.f.Dispatch || !x.f.DestroyContext || !x.f.Query))
            x.why = QStringLiteral("%1 lacks an FFX entry point").arg(QLatin1String(kFfxLoaderName));
        return x;
    }();
    return loaded;
}
// HDR linear colour, auto-exposure (as DLSS's IsHDR and AutoExposure); motion at render resolution, depth not inverted.
constexpr uint32_t kFrameFsrFlags = FFX_UPSCALE_ENABLE_HIGH_DYNAMIC_RANGE | FFX_UPSCALE_ENABLE_AUTO_EXPOSURE;

void *makeFsrContext(quint64 physical, quint64 device, void *gdpa, const QSize &maxRender, const QSize &maxOut,
                     QString *why)
{
    const Ffx &x = ffx();
    if (!x.why.isEmpty()) {
        *why = x.why;
        return nullptr;
    }
    ffxCreateBackendVKDesc backend = {};
    backend.header.type = FFX_API_CREATE_CONTEXT_DESC_TYPE_BACKEND_VK;
    backend.deviceContext = VkDeviceContext { reinterpret_cast<VkDevice>(quintptr(device)),
                                              reinterpret_cast<VkPhysicalDevice>(quintptr(physical)),
                                              reinterpret_cast<PFN_vkGetDeviceProcAddr>(gdpa) };
    ffxCreateContextDescUpscale create = {};
    create.header.type = FFX_API_CREATE_CONTEXT_DESC_TYPE_UPSCALE;
    create.header.pNext = &backend.header;
    create.flags = kFrameFsrFlags;
    create.maxRenderSize = { uint32_t(maxRender.width()), uint32_t(maxRender.height()) };
    create.maxUpscaleSize = { uint32_t(maxOut.width()), uint32_t(maxOut.height()) };
    ffxContext context = nullptr;
    const ffxReturnCode_t made = x.f.CreateContext(&context, &create.header, nullptr);
    if (made != FFX_API_RETURN_OK || !context) {
        *why = QStringLiteral("FFX made no upscale context for %1 x %2 to %3 x %4 (FFX %5)")
                   .arg(maxRender.width()).arg(maxRender.height()).arg(maxOut.width()).arg(maxOut.height())
                   .arg(int(made));
        return nullptr;
    }
    return context;
}

void dropFsrContext(void *context)
{
    if (!context || !ffx().f.DestroyContext)
        return;
    ffxContext c = context;
    ffx().f.DestroyContext(&c, nullptr);
}
#endif

struct Known
{
    quint64 instance = 0;
    quint64 physical = 0;
    void *gipa = nullptr;
    void *gdpa = nullptr;
    quint32 vendorId = 0;  // 0: a device the core did not make, whose card is not probed
    QByteArrayList lacks;  // what NGX asked for and the device was made without (vulkan_context.cpp)
    bool begun = false;    // methods may start on it: the windows of its start have their devices (startsDue)
};

// Why there is no DLSS on a device whose driver lacks what NGX asks for; empty where nothing is missing.
[[maybe_unused]] QString dlssLacks(const Known &known)
{
    return known.lacks.isEmpty() ? QString()
                                 : QStringLiteral("this graphics driver lacks %1, which DLSS needs")
                                       .arg(QString::fromLatin1(known.lacks.join(QByteArrayLiteral(", "))));
}

// P3/P4: a method's initialisation on one device, off every frame path (low priority: CPU work the frames outrank).
// DLSS: NGX initialised on the device (about 2 s). FSR: a warm context made and destroyed, so the render thread's
// context is the runtime's later, quick one (FFX's upscaler backend is given no queue: it never submits).
class UpscaleInitThread final : public QThread
{
public:
    UpscaleInitThread(UpscaleMethod method, const Known &known, quint64 device)
        : m_method(method), m_known(known), m_device(device)
    {
        setObjectName(method == UpscaleMethod::Dlss ? QStringLiteral("srpss-core-ngx-init")
                                                    : QStringLiteral("srpss-core-ffx-init"));
    }

protected:
    void run() override;

private:
    UpscaleMethod m_method;
    Known m_known;
    quint64 m_device;
};

struct Held
{
    UpscaleHold state = UpscaleHold::Pending;
    QString why;
    UpscaleInitThread *thread = nullptr; // joined and deleted at the device's release
};
// g_held, g_known and g_wanted, held briefly (never across a method's call or a join).
QMutex &g_heldMutex = *new QMutex;
// Per method: device -> its hold.
std::array<QHash<quint64, Held>, kUpscaleMethodCount> &g_held =
    *new std::array<QHash<quint64, Held>, kUpscaleMethodCount>;
QHash<quint64, Known> &g_known = *new QHash<quint64, Known>; // the core's devices, creation to release
bool g_wanted[kUpscaleMethodCount] = {};                     // upscalePrepare called (the method starts on each new device)
// With g_heldMutex: an initialisation left Pending (the probes wait on it).
QWaitCondition &g_initSettled = *new QWaitCondition;

// Under g_heldMutex: an initialisation of any method still running on a device of `physical`.
[[maybe_unused]] bool initPendingLocked(quint64 physical)
{
    for (const QHash<quint64, Held> &held : g_held) {
        for (auto it = held.cbegin(); it != held.cend(); ++it) {
            const auto known = g_known.constFind(it.key());
            if (it->state == UpscaleHold::Pending && known != g_known.cend() && known->physical == physical)
                return true;
        }
    }
    return false;
}

// ABI 76/79: each method's availability on one physical device, off every frame and the GUI thread (NGX loads itself on
// its first call: about 1.6 s on the RTX 4090). After any initialisation running on its GPU (then in milliseconds).
class UpscaleProbeThread final : public QThread
{
public:
    UpscaleProbeThread(const Known &known, quint64 device) : m_known(known), m_device(device)
    {
        setObjectName(QStringLiteral("srpss-core-upscale-probe"));
    }

protected:
    void run() override;

private:
    Known m_known;
    quint64 m_device;                  // a device on the physical device (FFX asks its versions through one)
};

struct Probe                           // from the first device on its card
{
    bool begun = false;
    bool done = false;
    QJsonObject answer;                // {"dlss": {"available", "why"}, "fsr": {...}} once done
    UpscaleProbeThread *thread = nullptr; // joined and deleted at the release of a device on its physical device
};
QMutex &g_probeMutex = *new QMutex; // g_probes only, held briefly (never across a method's call or a join)
QHash<quint64, Probe> &g_probes = *new QHash<quint64, Probe>; // physical device -> its probe

QJsonObject probeAnswer(bool available, const QString &why)
{
    return QJsonObject { { QStringLiteral("available"), available }, { QStringLiteral("why"), why } };
}

QJsonObject probeDlss(const Known &known)
{
    if (known.vendorId != kNvidia)
        return probeAnswer(false, QStringLiteral("DLSS needs an NVIDIA RTX graphics card"));
#if defined(SRPSS_HAS_DLSS)
    const Bridge &b = bridge();
    if (!b.requirements)
        return probeAnswer(false, b.why.isEmpty() ? QStringLiteral("the NGX bridge is not loaded") : b.why);
    unsigned result = 0;
    unsigned supported = 0;
    {
        UpscaleCallScope calls(UpscaleMethod::Dlss, false);
        b.requirements(reinterpret_cast<void *>(quintptr(known.instance)), reinterpret_cast<void *>(quintptr(known.physical)),
                       WidePath { coreModuleDir() }.text, WidePath { ngxDataPath() }.text, &result, &supported);
    }
    // NVSDK_NGX_FeatureSupportResult: 0 supported; 1 no NGX in the driver; 2 the driver too old; 4 the adapter
    // unsupported; 8 the OS too old; 16 not implemented.
    if (result != 1u)
        return probeAnswer(false, QStringLiteral("NGX could not check DLSS (%1)").arg(hexResult(result)));
    if (supported & 4u)
        return probeAnswer(false, QStringLiteral("this graphics card has no DLSS (it needs an NVIDIA RTX card)"));
    if (supported & 2u)
        return probeAnswer(false, QStringLiteral("the graphics driver is too old for DLSS"));
    if (supported & 8u)
        return probeAnswer(false, QStringLiteral("the operating system is too old for DLSS"));
    if (supported != 0u)
        return probeAnswer(false, QStringLiteral("the graphics driver offers no DLSS (0x%1)").arg(supported, 0, 16));
    // NGX judged the card, its driver's version and the system, not what the driver has.
    return probeAnswer(known.lacks.isEmpty(), dlssLacks(known));
#else
    Q_UNUSED(known)
    return probeAnswer(false, QStringLiteral("DLSS is not built into this core"));
#endif
}

QJsonObject probeFsr(const Known &known, quint64 device)
{
#if defined(SRPSS_HAS_FSR)
    const Ffx &x = ffx();
    if (!x.why.isEmpty())
        return probeAnswer(false, x.why);
    UpscaleCallScope calls(UpscaleMethod::Fsr, false);
    VkDeviceContext context = { reinterpret_cast<VkDevice>(quintptr(device)),
                                reinterpret_cast<VkPhysicalDevice>(quintptr(known.physical)),
                                reinterpret_cast<PFN_vkGetDeviceProcAddr>(known.gdpa) };
    ffxQueryDescGetVersions query = {};
    query.header.type = FFX_API_QUERY_DESC_TYPE_GET_VERSIONS;
    query.createDescType = FFX_API_CREATE_CONTEXT_DESC_TYPE_UPSCALE;
    query.device = &context;
    uint64_t count = 0;
    query.outputCount = &count;
    const ffxReturnCode_t result = x.f.Query(nullptr, &query.header);
    if (result != FFX_API_RETURN_OK || count == 0)
        return probeAnswer(false, QStringLiteral("AMD FSR offers no Vulkan upscaler on this graphics card (FFX %1)")
                                      .arg(int(result)));
    return probeAnswer(true, QString());
#else
    Q_UNUSED(known) Q_UNUSED(device)
    return probeAnswer(false, QStringLiteral("AMD FSR is not built into this core"));
#endif
}

void UpscaleProbeThread::run()
{
    {   // an initialisation running on this GPU (wanted at its device's start): answer after it, in milliseconds then,
        // instead of loading NGX ahead of it under the same lock (Ready 3.4 s from the device, not 2.0 s; ABI 78)
        QMutexLocker lock(&g_heldMutex);
        const QDeadlineTimer deadline(10000);
        while (initPendingLocked(m_known.physical) && !deadline.hasExpired())
            g_initSettled.wait(&g_heldMutex, deadline);
    }
    const QJsonObject answer { { QStringLiteral("dlss"), probeDlss(m_known) },
                               { QStringLiteral("fsr"), probeFsr(m_known, m_device) } };
    QMutexLocker lock(&g_probeMutex);
    Probe &probe = g_probes[m_known.physical];
    probe.answer = answer;
    probe.done = true;
}

// Under g_heldMutex (the device stays known meanwhile): its card's probe started once (a core with neither method answers
// at once).
void startProbeLocked(const Known &known, quint64 device)
{
    QMutexLocker lock(&g_probeMutex);
    Probe &probe = g_probes[known.physical];
    if (probe.begun)
        return;
    probe.begun = true;
#if defined(SRPSS_HAS_DLSS) || defined(SRPSS_HAS_FSR)
    probe.thread = new UpscaleProbeThread(known, device);
    probe.thread->start(QThread::LowPriority);
#else
    probe.answer = QJsonObject { { QStringLiteral("dlss"), probeDlss(known) },
                                 { QStringLiteral("fsr"), probeFsr(known, device) } };
    probe.done = true;
#endif
}

// Under g_heldMutex: the method's initialisation started on every device it may start on and not yet held.
void startKnownLocked(UpscaleMethod method)
{
    QHash<quint64, Held> &held = g_held[int(method)];
    for (auto it = g_known.cbegin(); it != g_known.cend(); ++it) {
        if (!it->begun || held.contains(it.key()))
            continue;
        Held h;
        h.thread = new UpscaleInitThread(method, *it, it.key());
        held.insert(it.key(), h).value().thread->start(QThread::LowPriority);
    }
}

// The windows made so far have their devices: the methods in use or wanted start on each, then the probe of its card.
void startsDue()
{
    QMutexLocker lock(&g_heldMutex);
    for (Known &known : g_known)
        known.begun = true;
    for (int m = 0; m < kUpscaleMethodCount; ++m) {
        if (g_wanted[m] || !g_held[m].isEmpty())
            startKnownLocked(UpscaleMethod(m));
    }
    for (auto it = g_known.cbegin(); it != g_known.cend(); ++it) {
        if (it->vendorId != 0)
            startProbeLocked(*it, it.key());
    }
}

// Under no lock of ours, on any thread: startsDue once the GUI thread is back in its event loop (upscalers.h); now where
// there is none.
void startsSoon()
{
    QCoreApplication *app = QCoreApplication::instance();
    if (!app || !QMetaObject::invokeMethod(app, []() { startsDue(); }, Qt::QueuedConnection))
        startsDue();
}

void UpscaleInitThread::run()
{
    QString why;
    bool ok = false;
    if (m_method == UpscaleMethod::Dlss) {
#if defined(SRPSS_HAS_DLSS)
        const Bridge &b = bridge();
        if (!b.init) {
            why = b.why.isEmpty() ? QStringLiteral("the NGX bridge is not loaded") : b.why;
        } else if (!m_known.lacks.isEmpty()) {
            why = dlssLacks(m_known);         // NGX would start, and refuse every feature
        } else {
            unsigned result = 0;
            UpscaleCallScope calls(UpscaleMethod::Dlss, false);
            ok = b.init(reinterpret_cast<void *>(quintptr(m_known.instance)),
                        reinterpret_cast<void *>(quintptr(m_known.physical)),
                        reinterpret_cast<void *>(quintptr(m_device)), m_known.gipa, m_known.gdpa,
                        WidePath { coreModuleDir() }.text, WidePath { ngxDataPath() }.text, &result);
            if (!ok)
                why = QStringLiteral("NGX refused the device (%1)").arg(hexResult(result));
        }
#else
        why = QStringLiteral("DLSS is not built into this core");
#endif
    } else {
#if defined(SRPSS_HAS_FSR)
        UpscaleCallScope calls(UpscaleMethod::Fsr, false);
        void *warm = makeFsrContext(m_known.physical, m_device, m_known.gdpa, QSize(64, 64), QSize(96, 96), &why);
        ok = warm != nullptr;
        dropFsrContext(warm);
#else
        why = QStringLiteral("AMD FSR is not built into this core");
#endif
    }
    QMutexLocker lock(&g_heldMutex);
    QHash<quint64, Held> &held = g_held[int(m_method)];
    const auto it = held.find(m_device);
    if (it != held.end()) {
        it->state = ok ? UpscaleHold::Ready : UpscaleHold::Failed;
        it->why = why;
    }
    g_initSettled.wakeAll();
}

const char *holdName(UpscaleHold hold)
{
    return hold == UpscaleHold::Ready ? "ready" : hold == UpscaleHold::Failed ? "failed" : "pending";
}
} // namespace

QLatin1String upscaleMethodName(UpscaleMethod method)
{
    return method == UpscaleMethod::Fsr ? QLatin1String("fsr") : QLatin1String("dlss");
}

UpscaleCallScope::UpscaleCallScope(UpscaleMethod method, bool tryOnly, bool makes) : m_method(method)
{
    QMutex &calls = g_upscaleCalls[int(method)];
    const bool driver = method == UpscaleMethod::Dlss && (makes || !tryOnly);
    if (tryOnly) {
        m_driver = driver && g_driverTurn.tryLock();
        m_held = m_driver == driver && calls.tryLock();
        return;
    }
    if (driver) {
        g_driverTurn.lock();
        m_driver = true;
    }
    calls.lock();
    m_held = true;
}

UpscaleCallScope::~UpscaleCallScope()
{
    if (m_held)
        g_upscaleCalls[int(m_method)].unlock();
    if (m_driver)
        g_driverTurn.unlock();
}

UpscaleDriverScope::UpscaleDriverScope() { g_driverTurn.lock(); }
UpscaleDriverScope::~UpscaleDriverScope() { g_driverTurn.unlock(); }

void upscaleDeviceKnown(quint64 instance, quint64 physicalDevice, quint64 device, void *getInstanceProcAddr,
                        void *getDeviceProcAddr, quint32 vendorId, const QByteArrayList &lacks)
{
    {
        QMutexLocker lock(&g_heldMutex);
        g_known.insert(device, Known { instance, physicalDevice, getInstanceProcAddr, getDeviceProcAddr, vendorId,
                                       lacks });
        QMutexLocker probes(&g_probeMutex);
        g_probes[physicalDevice];             // asked for from here on, and pending
    }
    startsSoon();
}

void upscalePrepare(UpscaleMethod method)
{
    {
        QMutexLocker lock(&g_heldMutex);
        g_wanted[int(method)] = true;
    }
    startsSoon();
}

QJsonObject upscaleAvailability(quint64 physicalDevice)
{
    QMutexLocker lock(&g_probeMutex);
    const auto probe = g_probes.constFind(physicalDevice);
    if (probe == g_probes.cend()) {
        const QJsonObject none = probeAnswer(false, QStringLiteral("the core made no device on this graphics card"));
        return QJsonObject { { QStringLiteral("dlss"), none }, { QStringLiteral("fsr"), none } };
    }
    if (probe->done)
        return probe->answer;
    const QJsonObject pending { { QStringLiteral("available"), false }, { QStringLiteral("why"), QString() },
                                { QStringLiteral("pending"), true } };
    return QJsonObject { { QStringLiteral("dlss"), pending }, { QStringLiteral("fsr"), pending } };
}

bool upscaleCallsIdle(UpscaleMethod method, bool makes)
{
    const UpscaleCallScope probe(method, true, makes);
    return probe.held();
}

UpscaleHold upscaleDeviceRequest(UpscaleMethod method, quint64 instance, quint64 physicalDevice, quint64 device,
                                 void *getInstanceProcAddr, void *getDeviceProcAddr, QString *why)
{
    UpscaleInitThread *running = nullptr;
    {
        QMutexLocker lock(&g_heldMutex);
        auto known = g_known.find(device);
        if (known == g_known.end())      // a device the core did not make (a harness's): known from its request
            known = g_known.insert(device, Known { instance, physicalDevice, getInstanceProcAddr, getDeviceProcAddr });
        known->begun = true;             // its window draws
        startKnownLocked(method);
        const auto it = g_held[int(method)].find(device);
        if (it->state != UpscaleHold::Pending || !upscaleWaitReady()) {
            if (why)
                *why = it->why;
            return it->state;
        }
        running = it->thread;
    }
    running->wait();                  // upscale_wait_ready (harness): the take's frames are the method's from its first
    return upscaleDeviceState(method, device, why);
}

UpscaleHold upscaleDeviceState(UpscaleMethod method, quint64 device, QString *why)
{
    QMutexLocker lock(&g_heldMutex);
    const QHash<quint64, Held> &held = g_held[int(method)];
    const auto it = held.constFind(device);
    if (it == held.cend())
        return UpscaleHold::Pending;
    if (why)
        *why = it->why;
    return it->state;
}

bool upscaleDeviceRelease(quint64 device)
{
    UpscaleInitThread *threads[kUpscaleMethodCount] = {};
    UpscaleProbeThread *probe = nullptr;
    {
        QMutexLocker lock(&g_heldMutex);
        const auto known = g_known.constFind(device);
        if (known != g_known.cend()) {   // its physical device's probe ends before the device (and instance)
            QMutexLocker probes(&g_probeMutex);
            const auto it = g_probes.find(known->physical);
            if (it != g_probes.end())
                std::swap(probe, it->thread);
        }
        g_known.remove(device);          // no initialisation starts on it from here
        for (int m = 0; m < kUpscaleMethodCount; ++m) {
            const auto it = g_held[m].constFind(device);
            if (it != g_held[m].cend())
                threads[m] = it->thread;
        }
    }
    if (probe) {                         // joined whether or not a method was ever asked of this device
        probe->wait();
        delete probe;
    }
    for (UpscaleInitThread *thread : threads) {
        if (thread)
            thread->wait();              // a running initialisation ends before its device goes
    }
    bool ngxHeld = false;
    {
        QMutexLocker lock(&g_heldMutex);
        const auto it = g_held[int(UpscaleMethod::Dlss)].constFind(device);
        ngxHeld = it != g_held[int(UpscaleMethod::Dlss)].cend() && it->state == UpscaleHold::Ready;
        for (QHash<quint64, Held> &held : g_held)
            held.remove(device);
    }
    for (UpscaleInitThread *thread : threads)
        delete thread;
#if defined(SRPSS_HAS_DLSS)
    if (ngxHeld && bridge().shutdown) {
        UpscaleCallScope calls(UpscaleMethod::Dlss, false);
        bridge().shutdown(reinterpret_cast<void *>(quintptr(device)));
    }
#endif
    return ngxHeld;
}

void noteUpscaleFrame(bool evaluated)
{
    countWork(evaluated ? FrameWork::Upscales : FrameWork::Lifts);
    if (evaluated)
        g_upscaleEvaluated.fetchAndAddRelaxed(1);
    else
        g_upscaleLifted.fetchAndAddRelaxed(1);
}

void noteUpscaleMade() { g_upscaleMade.fetchAndAddRelaxed(1); }

void noteDlssModel(int asked, char runs)
{
    g_dlssModelAsked.storeRelaxed(asked);
    g_dlssModelRuns.storeRelaxed(int(runs));
}

void noteUpscaleView(int index, quint64 objects, bool sameImage)
{
    g_upscaleViewObjects[index].storeRelaxed(objects);
    g_upscaleViewSameImage[index].fetchAndAddRelaxed(sameImage ? 1 : 0);
}

void noteUpscaleRefusal(UpscaleMethod method, const QSize &render, const QSize &card, const QString &why)
{
    g_upscaleRefusals.fetchAndAddRelaxed(1);
    QMutexLocker lock(&g_refusedMutex);
    while (g_refused.size() >= kUpscaleRefusalsKept)
        g_refused.removeFirst();
    g_refused.append(QJsonObject { { QStringLiteral("method"), upscaleMethodName(method) },
                                   { QStringLiteral("render"), QJsonArray { render.width(), render.height() } },
                                   { QStringLiteral("card"), QJsonArray { card.width(), card.height() } },
                                   { QStringLiteral("why"), why } });
}

QJsonObject upscaleStateJson()
{
    QJsonArray refused;
    {
        QMutexLocker lock(&g_refusedMutex);
        refused = g_refused;
    }
    QJsonArray devices;
    {
        QMutexLocker lock(&g_heldMutex);
        for (int m = 0; m < kUpscaleMethodCount; ++m) {
            for (auto it = g_held[m].cbegin(); it != g_held[m].cend(); ++it)
                devices.append(QJsonObject { { QStringLiteral("device"), QString::number(it.key()) },
                                             { QStringLiteral("method"), upscaleMethodName(UpscaleMethod(m)) },
                                             { QStringLiteral("state"), QLatin1String(holdName(it->state)) },
                                             { QStringLiteral("why"), it->why } });
        }
    }
    QJsonArray viewGenerations;
    QJsonArray viewSameImage;
    for (int i = 0; i < kUpscaleViews; ++i) {
        viewGenerations.append(double(g_upscaleViewObjects[i].loadRelaxed()));
        viewSameImage.append(g_upscaleViewSameImage[i].loadRelaxed());
    }
    const auto letter = [](int value) { return value ? QString(QChar(value)) : QString(); };
    const int asked = g_dlssModelAsked.loadRelaxed();
    return QJsonObject { { QStringLiteral("devices"), devices },
                         { QStringLiteral("dlss_model"),
                           QJsonObject { { QStringLiteral("asked"), letter(asked ? 'a' - 1 + asked : 0) },
                                         { QStringLiteral("runs"), letter(g_dlssModelRuns.loadRelaxed()) } } },
                         { QStringLiteral("device_extension_questions"), g_deviceExtensionQuestions.loadAcquire() },
                         { QStringLiteral("view_generations"), viewGenerations },
                         { QStringLiteral("view_same_image"), viewSameImage },
                         { QStringLiteral("lifted"), double(g_upscaleLifted.loadRelaxed()) },
                         { QStringLiteral("evaluated"), double(g_upscaleEvaluated.loadRelaxed()) },
                         { QStringLiteral("made"), double(g_upscaleMade.loadRelaxed()) },
                         { QStringLiteral("refusals"), double(g_upscaleRefusals.loadRelaxed()) },
                         { QStringLiteral("refused"), refused },
                         { QStringLiteral("wait_ready"), upscaleWaitReady() },
                         { QStringLiteral("lift_only"), upscaleLiftOnly() } };
}

#if defined(SRPSS_HAS_DLSS)
namespace {
// NVSDK_NGX_DLSS_Feature_Flags (nvsdk_ngx_defs.h): IsHDR, MVLowRes, AutoExposure.
constexpr int kFrameDlssFlags = (1 << 0) | (1 << 1) | (1 << 6);

SrpssNgxImage frameImage(const DlssImage &image, bool write)
{
    return SrpssNgxImage { reinterpret_cast<void *>(quintptr(image.image)), reinterpret_cast<void *>(quintptr(image.view)),
                           unsigned(image.format), unsigned(image.size.width()), unsigned(image.size.height()),
                           write ? 1 : 0 };
}
} // namespace
#endif

void *dlssCreateFeature(quint64 device, void *commandBuffer, const QSize &render, const QSize &out, int quality,
                        int model, unsigned *result)
{
#if defined(SRPSS_HAS_DLSS)
    const Bridge &b = bridge();
    if (!b.create || render.isEmpty() || out.isEmpty() || upscaleRefuseFeature())
        return nullptr;
    char ran = 0;
    void *feature = b.create(reinterpret_cast<void *>(quintptr(device)), commandBuffer, unsigned(render.width()),
                             unsigned(render.height()), unsigned(out.width()), unsigned(out.height()), quality,
                             kFrameDlssFlags, model, &ran, result);
    if (feature)
        noteDlssModel(model, ran);
    return feature;
#else
    Q_UNUSED(device) Q_UNUSED(commandBuffer) Q_UNUSED(render) Q_UNUSED(out) Q_UNUSED(quality) Q_UNUSED(model)
    Q_UNUSED(result)
    return nullptr;
#endif
}

QString dlssMessages()
{
#if defined(SRPSS_HAS_DLSS)
    char text[12288];
    if (bridge().messages && bridge().messages(text, int(sizeof(text))) > 0)
        return QString::fromLocal8Bit(text).trimmed();
#endif
    return QString();
}

void dlssReleaseFeature(void *feature)
{
#if defined(SRPSS_HAS_DLSS)
    if (feature && bridge().release) {
        UpscaleCallScope calls(UpscaleMethod::Dlss, false);
        bridge().release(feature);
    }
#else
    Q_UNUSED(feature)
#endif
}

unsigned dlssEvaluate(quint64 device, void *commandBuffer, void *feature, const DlssImage &colour,
                      const DlssImage &depth, const DlssImage &motion, const DlssImage &out, const QSize &render,
                      const QPoint &inputBase, const QPoint &outBase, const QPointF &jitter, bool reset,
                      float frameTimeMs)
{
#if defined(SRPSS_HAS_DLSS)
    const Bridge &b = bridge();
    if (!b.evaluate)
        return 0;
    const SrpssNgxImage c = frameImage(colour, false);
    const SrpssNgxImage d = frameImage(depth, false);
    const SrpssNgxImage m = frameImage(motion, false);
    const SrpssNgxImage o = frameImage(out, true);
    return b.evaluate(reinterpret_cast<void *>(quintptr(device)), commandBuffer, feature, &c, &d, &m, &o,
                      unsigned(render.width()), unsigned(render.height()), unsigned(inputBase.x()),
                      unsigned(inputBase.y()), unsigned(outBase.x()), unsigned(outBase.y()), float(jitter.x()),
                      float(jitter.y()), 1.0f, 1.0f, reset ? 1 : 0, frameTimeMs);
#else
    Q_UNUSED(device) Q_UNUSED(commandBuffer) Q_UNUSED(feature) Q_UNUSED(colour) Q_UNUSED(depth) Q_UNUSED(motion)
    Q_UNUSED(out) Q_UNUSED(render) Q_UNUSED(inputBase) Q_UNUSED(outBase) Q_UNUSED(jitter) Q_UNUSED(reset)
    Q_UNUSED(frameTimeMs)
    return 0;
#endif
}

void *fsrCreateContext(quint64 physicalDevice, quint64 device, void *getDeviceProcAddr, const QSize &maxRender,
                       const QSize &maxOut, QString *why)
{
#if defined(SRPSS_HAS_FSR)
    if (upscaleRefuseFeature()) {
        *why = QStringLiteral("refused (stage_control upscale_refuse_feature)");
        return nullptr;
    }
    return makeFsrContext(physicalDevice, device, getDeviceProcAddr, maxRender, maxOut, why);
#else
    Q_UNUSED(physicalDevice) Q_UNUSED(device) Q_UNUSED(getDeviceProcAddr) Q_UNUSED(maxRender) Q_UNUSED(maxOut)
    *why = QStringLiteral("AMD FSR is not built into this core");
    return nullptr;
#endif
}

void fsrReleaseContext(void *context)
{
#if defined(SRPSS_HAS_FSR)
    if (context) {
        UpscaleCallScope calls(UpscaleMethod::Fsr, false);
        dropFsrContext(context);
    }
#else
    Q_UNUSED(context)
#endif
}

#if defined(SRPSS_HAS_FSR)
namespace {
FfxApiResource fsrResource(const FsrImage &image, bool output)
{
    FfxApiResourceDescription desc = {};
    desc.type = FFX_API_RESOURCE_TYPE_TEXTURE2D;
    desc.format = image.depth ? uint32_t(FFX_API_SURFACE_FORMAT_R32_FLOAT)
                              : uint32_t(FFX_API_SURFACE_FORMAT_R16G16B16A16_FLOAT);
    desc.width = uint32_t(image.size.width());
    desc.height = uint32_t(image.size.height());
    desc.depth = 1;
    desc.mipCount = 1;
    desc.flags = FFX_API_RESOURCE_FLAGS_NONE;
    desc.usage = output ? uint32_t(FFX_API_RESOURCE_USAGE_UAV)
                        : image.depth ? uint32_t(FFX_API_RESOURCE_USAGE_DEPTHTARGET)
                                      : uint32_t(FFX_API_RESOURCE_USAGE_READ_ONLY);
    return ffxApiGetResourceVK(reinterpret_cast<void *>(quintptr(image.image)), desc,
                               output ? FFX_API_RESOURCE_STATE_UNORDERED_ACCESS : FFX_API_RESOURCE_STATE_COMPUTE_READ);
}
} // namespace
#endif

int fsrDispatch(void *context, void *commandBuffer, const FsrFrame &frame)
{
#if defined(SRPSS_HAS_FSR)
    if (!context || !ffx().f.Dispatch)
        return -1;
    ffxDispatchDescUpscale d = {};
    d.header.type = FFX_API_DISPATCH_DESC_TYPE_UPSCALE;
    d.commandList = commandBuffer;
    d.color = fsrResource(frame.colour, false);
    d.depth = fsrResource(frame.depth, false);
    d.motionVectors = fsrResource(frame.motion, false);
    d.output = fsrResource(frame.out, true);
    d.jitterOffset = { float(frame.jitter.x()), float(frame.jitter.y()) };
    d.motionVectorScale = { 1.0f, 1.0f };          // render pixels, as DLSS reads them
    d.renderSize = { uint32_t(frame.render.width()), uint32_t(frame.render.height()) };
    d.upscaleSize = { uint32_t(frame.card.width()), uint32_t(frame.card.height()) };
    d.enableSharpening = false;
    d.sharpness = 0.0f;
    d.frameTimeDelta = frame.frameTimeMs;
    d.preExposure = 1.0f;
    d.reset = frame.reset;
    d.cameraNear = frame.cameraNear;
    d.cameraFar = frame.cameraFar;
    d.cameraFovAngleVertical = frame.fovY;
    d.viewSpaceToMetersFactor = 1.0f;
    d.flags = 0;
    ffxContext c = context;
    return int(ffx().f.Dispatch(&c, &d.header));
#else
    Q_UNUSED(context) Q_UNUSED(commandBuffer) Q_UNUSED(frame)
    return -1;
#endif
}

} // namespace srpss_core
