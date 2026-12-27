#include "vulkan_context.h"
#include "upscalers.h"

#include "job_service.h"
#include "pipeline_cache.h"

#include <rhi/qrhi.h>
#include <rhi/qrhi_platform.h>

#include <QtCore/QAtomicInteger>
#include <QtCore/QByteArray>
#include <QtCore/QByteArrayList>
#include <QtCore/QElapsedTimer>
#include <QtCore/QHash>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>
#include <QtCore/QList>
#include <QtCore/QMutex>
#include <QtCore/QVersionNumber>
#include <QtGui/QVulkanFunctions>
#include <QtGui/QVulkanInstance>
// N3.6, checkpoint audit 11 M1 (harness only): the device-function table Qt's QRhi submits through
// (QVulkanDeviceFunctionsPrivate::m_funcs), Qt6::GuiPrivate, pinned to PySide6's exact Qt like every QRhi use.
#include <QtGui/private/qvulkanfunctions_p.h>
#include <QtQuick/QQuickGraphicsConfiguration>
#include <QtQuick/QQuickGraphicsDevice>
#include <QtQuick/QQuickWindow>

#ifndef VK_NO_PROTOTYPES
#define VK_NO_PROTOTYPES // the module never links vulkan-1.lib: every entry point comes from the loader at run time
#endif
#include <vulkan/vulkan.h>

// No STL container, lock or function wrapper anywhere in the core: their code lives in msvcp140.dll, whose in-process
// copy is shiboken6's older one (rendering/native/runtime_check.py refuses a module that imports it). Qt's instead.
#include <cstring>

#ifdef Q_OS_WIN
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#elif defined(Q_OS_LINUX)
#include <QtCore/QCoreApplication>
#include <QtCore/QFileInfo>
#include <QtCore/QThread>
#include <QtGui/QGuiApplication>
#include <dlfcn.h>
#include <execinfo.h>
#include <sys/syscall.h>
#include <unistd.h>
#if (!defined(__GNUC__) && !defined(__clang__)) || !defined(__x86_64__)
#error "Linux Vulkan table exchange requires GCC/Clang amd64"
#endif
static_assert(sizeof(void *) == 8 && __atomic_always_lock_free(sizeof(PFN_vkVoidFunction), nullptr),
              "Linux Vulkan function-pointer exchange must be lock-free");
#endif

namespace srpss_core {

namespace {

const char kValidationLayer[] = "VK_LAYER_KHRONOS_validation";

// vkGetPhysicalDeviceWin32PresentationSupportKHR without the platform header (VK_KHR_win32_surface); it "can be
// called prior to creating a surface".
#ifdef Q_OS_WIN
typedef VkBool32(VKAPI_PTR *PfnWin32PresentationSupport)(VkPhysicalDevice, uint32_t);
#endif

struct Loader
{
#ifdef Q_OS_WIN
    HMODULE library = nullptr;
#else
    void *library = nullptr;
#endif
    PFN_vkGetInstanceProcAddr getInstanceProcAddr = nullptr;

    Loader() = default;
    Loader(const Loader &) = delete;
    Loader &operator=(const Loader &) = delete;
    ~Loader()
    {
        if (library)
#ifdef Q_OS_WIN
            FreeLibrary(library); // balances LoadLibraryW (Qt holds its own reference)
#else
            dlclose(library);
#endif
    }

    bool load(QString *error)
    {
#ifdef Q_OS_WIN
        library = LoadLibraryW(L"vulkan-1.dll"); // the loader the driver installed; Qt loads the same one
        if (!library) {
            *error = QStringLiteral("vulkan-1.dll could not be loaded (Win32 error %1)").arg(GetLastError());
            return false;
        }
        getInstanceProcAddr = reinterpret_cast<PFN_vkGetInstanceProcAddr>(
            reinterpret_cast<void *>(GetProcAddress(library, "vkGetInstanceProcAddr")));
        if (!getInstanceProcAddr) {
            *error = QStringLiteral("vulkan-1.dll exports no vkGetInstanceProcAddr");
            return false;
        }
#else
        library = dlopen("libvulkan.so.1", RTLD_NOW | RTLD_LOCAL);
        if (!library) {
            *error = QStringLiteral("libvulkan.so.1 could not be loaded: %1").arg(QString::fromLocal8Bit(dlerror()));
            return false;
        }
        dlerror();
        getInstanceProcAddr = reinterpret_cast<PFN_vkGetInstanceProcAddr>(dlsym(library, "vkGetInstanceProcAddr"));
        const char *failure = dlerror();
        if (failure || !getInstanceProcAddr) {
            *error = QStringLiteral("libvulkan.so.1 exports no usable vkGetInstanceProcAddr: %1")
                         .arg(failure ? QString::fromLocal8Bit(failure) : QStringLiteral("null symbol"));
            return false;
        }
#endif
        return true;
    }

    template <typename F>
    F get(VkInstance instance, const char *name) const
    {
        return reinterpret_cast<F>(getInstanceProcAddr(instance, name));
    }
};

QJsonArray byteArrayList(const QByteArrayList &list)
{
    QJsonArray a;
    for (const QByteArray &s : list)
        a.append(QString::fromUtf8(s));
    return a;
}

QString vkResultName(VkResult r)
{
    return QStringLiteral("VkResult %1").arg(int(r));
}

// Every debug-utils message, counted per phase. Qt's own QRhi filter hides two known false positives
// ("Mapping an image with layout ..." and VUID-VkDescriptorSetAllocateInfo-descriptorPool-00307, facts E2); they are
// counted apart, never as clean, and nothing else is set aside. Errors and warnings keep their phase, thread and the
// caller's stack, so the harness attributes each to its owner (Qt's recorded defects are excused only by id there).
struct MessageStats
{
    struct Counts
    {
        int errors = 0;
        int warnings = 0;
        int info = 0;
        int qtKnownFalsePositives = 0;
    };

    QMutex mutex;
    QString phase = QStringLiteral("create");
    QStringList order { QStringLiteral("create") };
    QHash<QString, Counts> counts;
    QJsonArray entries;                 // errors and warnings with phase, thread, the caller's stack and a count
    QHash<QString, qsizetype> entryIndex; // (phase, id, severity, first caller) -> its entry
    int entriesDropped = 0;             // distinct messages beyond the entry cap

    void setPhase(const QString &p)
    {
        QMutexLocker lock(&mutex);
        phase = p;
        if (!order.contains(p))
            order.append(p);
    }

    QJsonObject toJson()
    {
        QMutexLocker lock(&mutex);
        QJsonObject perPhase;
        int errors = 0;
        int warnings = 0;
        for (const QString &p : order) {
            const Counts c = counts[p];
            QJsonObject o;
            o.insert(QStringLiteral("errors"), c.errors);
            o.insert(QStringLiteral("warnings"), c.warnings);
            o.insert(QStringLiteral("info"), c.info);
            o.insert(QStringLiteral("qt_known_false_positives"), c.qtKnownFalsePositives);
            perPhase.insert(p, o);
            errors += c.errors;
            warnings += c.warnings;
        }
        QJsonObject o;
        o.insert(QStringLiteral("per_phase"), perPhase);
        o.insert(QStringLiteral("errors"), errors);
        o.insert(QStringLiteral("warnings"), warnings);
        o.insert(QStringLiteral("entries"), entries);
        o.insert(QStringLiteral("entries_dropped"), entriesDropped);
        return o;
    }
};

// The calling thread's description (Qt names its QThreads with SetThreadDescription) and id.
QString threadLabel()
{
#ifdef Q_OS_WIN
    using GetDescription = HRESULT(WINAPI *)(HANDLE, PWSTR *);
    static const auto getDescription = reinterpret_cast<GetDescription>(
        reinterpret_cast<void *>(GetProcAddress(GetModuleHandleW(L"kernel32.dll"), "GetThreadDescription")));
    QString name;
    if (getDescription) {
        PWSTR text = nullptr;
        if (SUCCEEDED(getDescription(GetCurrentThread(), &text)) && text) {
            name = QString::fromWCharArray(text);
            LocalFree(text);
        }
    }
    return QStringLiteral("%1 (tid %2)").arg(name.isEmpty() ? QStringLiteral("unnamed") : name)
        .arg(qulonglong(GetCurrentThreadId()));
#else
    const QString name = QThread::currentThread()->objectName();
    return QStringLiteral("%1 (tid %2)").arg(name.isEmpty() ? QStringLiteral("unnamed") : name)
        .arg(qlonglong(syscall(SYS_gettid)));
#endif
}

// The caller's stack as module+offset (unwind data only, no symbols): who called the Vulkan entry point the layer
// reports on (this module, Qt6Gui.dll's QRhi, Qt6Quick.dll, the driver) is the first non-layer, non-loader frame.
QJsonArray callerStack()
{
#ifdef Q_OS_WIN
    void *frames[48];
    const USHORT n = CaptureStackBackTrace(2, 48, frames, nullptr);
    QJsonArray out;
    for (USHORT i = 0; i < n; ++i) {
        HMODULE module = nullptr;
        QString name = QStringLiteral("?");
        quintptr offset = quintptr(frames[i]);
        if (GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                               reinterpret_cast<LPCWSTR>(frames[i]), &module)
            && module) {
            wchar_t path[MAX_PATH];
            const DWORD len = GetModuleFileNameW(module, path, MAX_PATH);
            const QString full = QString::fromWCharArray(path, int(len));
            name = full.mid(full.lastIndexOf(QLatin1Char('\\')) + 1);
            offset = quintptr(frames[i]) - reinterpret_cast<quintptr>(module);
        }
        out.append(QStringLiteral("%1+0x%2").arg(name).arg(qulonglong(offset), 0, 16));
    }
    return out;
#else
    void *frames[50]; // the same 48-frame bound, excluding this helper and the messenger callback
    const int n = backtrace(frames, int(sizeof(frames) / sizeof(frames[0])));
    QJsonArray out;
    for (int i = 2; i < n; ++i) {
        Dl_info info = {};
        if (dladdr(frames[i], &info) && info.dli_fname && info.dli_fbase) {
            const QString name = QFileInfo(QString::fromLocal8Bit(info.dli_fname)).fileName();
            const quintptr offset = quintptr(frames[i]) - reinterpret_cast<quintptr>(info.dli_fbase);
            out.append(QStringLiteral("%1+0x%2").arg(name).arg(qulonglong(offset), 0, 16));
        } else {
            out.append(QStringLiteral("unresolved@0x%1").arg(qulonglong(quintptr(frames[i])), 0, 16));
        }
    }
    if (out.isEmpty())
        out.append(QStringLiteral("stack unavailable: no caller frames"));
    return out;
#endif
}

#ifdef Q_OS_LINUX
bool linuxNotCallerFrame(const QString &frame)
{
    const QString module = frame.section(QStringLiteral("+0x"), 0, 0);
    if (module.startsWith(QStringLiteral("libVkLayer_")) && module.endsWith(QStringLiteral(".so")))
        return true;
    const QString soname = QStringLiteral("libvulkan.so.1");
    if (module == soname)
        return true;
    if (!module.startsWith(soname + QLatin1Char('.')))
        return false;
    for (const QString &part : module.mid(soname.size() + 1).split(QLatin1Char('.'))) {
        if (part.isEmpty())
            return false;
        for (QChar c : part) {
            if (c < QLatin1Char('0') || c > QLatin1Char('9'))
                return false;
        }
    }
    return true;
}
#endif

VKAPI_ATTR VkBool32 VKAPI_CALL debugCallback(VkDebugUtilsMessageSeverityFlagBitsEXT severity,
                                             VkDebugUtilsMessageTypeFlagsEXT types,
                                             const VkDebugUtilsMessengerCallbackDataEXT *data, void *user)
{
    auto *stats = static_cast<MessageStats *>(user);
    const char *message = (data && data->pMessage) ? data->pMessage : "";
    const char *id = (data && data->pMessageIdName) ? data->pMessageIdName : "";
    const bool qtKnown = std::strstr(message, "Mapping an image with layout") != nullptr
        || std::strstr(id, "VUID-VkDescriptorSetAllocateInfo-descriptorPool-00307") != nullptr
        || std::strstr(message, "VUID-VkDescriptorSetAllocateInfo-descriptorPool-00307") != nullptr;
    const bool error = (severity & VK_DEBUG_UTILS_MESSAGE_SEVERITY_ERROR_BIT_EXT) != 0;
    const bool warning = (severity & VK_DEBUG_UTILS_MESSAGE_SEVERITY_WARNING_BIT_EXT) != 0;
    QJsonArray stack;
    QString thread;
    if (error || warning) { // outside the lock: the stack and the thread are the caller's own
        stack = callerStack();
        thread = threadLabel();
    }
    QMutexLocker lock(&stats->mutex);
    MessageStats::Counts &c = stats->counts[stats->phase];
    if (qtKnown && (error || warning))
        ++c.qtKnownFalsePositives;
    else if (error)
        ++c.errors;
    else if (warning)
        ++c.warnings;
    else
        ++c.info;
    if (!(error || warning))
        return VK_FALSE;
    // One entry per (phase, id, severity, the first caller below the layer and the loader), with a count: a message
    // repeated every frame or every creation stays one entry, and two callers of one id stay apart.
    QString caller;
    for (qsizetype i = 0; i < stack.size(); ++i) {
        const QString text = stack.at(i).toString();
#ifdef Q_OS_LINUX
        if (!linuxNotCallerFrame(text)) {
#else
        if (!text.startsWith(QStringLiteral("VkLayer_")) && !text.startsWith(QStringLiteral("vulkan-1.dll"))) {
#endif
            caller = text.section(QStringLiteral("+0x"), 0, 0);
            break;
        }
    }
    const QString key = stats->phase + QStringLiteral("|") + QString::fromUtf8(id) + QStringLiteral("|")
        + (error ? QStringLiteral("error") : QStringLiteral("warning")) + QStringLiteral("|") + caller;
    const auto known = stats->entryIndex.constFind(key);
    if (known != stats->entryIndex.cend()) {
        QJsonObject e = stats->entries.at(known.value()).toObject();
        e.insert(QStringLiteral("count"), e.value(QStringLiteral("count")).toInt() + 1);
        stats->entries.replace(known.value(), e);
        return VK_FALSE;
    }
    if (stats->entries.size() < 400) {
        QJsonObject e;
        e.insert(QStringLiteral("count"), 1);
        e.insert(QStringLiteral("first_caller"), caller);
        e.insert(QStringLiteral("phase"), stats->phase);
        e.insert(QStringLiteral("source"), QStringLiteral("our_instance"));
        e.insert(QStringLiteral("severity"), error ? QStringLiteral("error") : QStringLiteral("warning"));
        e.insert(QStringLiteral("type"), int(types));
        e.insert(QStringLiteral("id"), QString::fromUtf8(id));
        e.insert(QStringLiteral("message"), QString::fromUtf8(message).left(4000));
        e.insert(QStringLiteral("qt_known_false_positive"), qtKnown);
        e.insert(QStringLiteral("thread"), thread);
        e.insert(QStringLiteral("stack"), stack);
        QJsonArray objects;
        for (uint32_t i = 0; data && i < data->objectCount; ++i) {
            const VkDebugUtilsObjectNameInfoEXT &obj = data->pObjects[i];
            QJsonObject ob;
            ob.insert(QStringLiteral("type"), int(obj.objectType));
            ob.insert(QStringLiteral("handle"), QStringLiteral("0x%1").arg(qulonglong(obj.objectHandle), 0, 16));
            if (obj.pObjectName)
                ob.insert(QStringLiteral("name"), QString::fromUtf8(obj.pObjectName));
            objects.append(ob);
        }
        e.insert(QStringLiteral("objects"), objects);
        stats->entryIndex.insert(key, stats->entries.size());
        stats->entries.append(e);
    } else {
        ++stats->entriesDropped; // counted by the harness as unexplained (never silently clean)
    }
    return VK_FALSE;
}

// The process instance.
struct Instance
{
    Loader loader;
    VkInstance instance = VK_NULL_HANDLE;
    VkDebugUtilsMessengerEXT messenger = VK_NULL_HANDLE;
    PFN_vkDestroyInstance destroyInstance = nullptr;
    PFN_vkDestroyDebugUtilsMessengerEXT destroyMessenger = nullptr;
    std::unique_ptr<QVulkanInstance> adopted; // adopts `instance` (QRhi and Qt Quick see this one)
    MessageStats stats;                       // outlives the messenger (deleted with the instance)
    bool validationLoaded = false;
#ifdef Q_OS_LINUX
    QString qpa; // immutable actual platform identity, read without GUI queries during device replacement
#endif
    QAtomicInt liveDevices { 0 };
};

Instance *g_instance = nullptr;

// Linux_Plan (8 Dec, "Did it run hardware vulkan?"): the device a window or hidden host of this core renders on, named
// once per device made, in Qt's log (the product's screensaver_qml.log): a desktop GPU, WSL's Dozen on D3D12 or a CPU
// device (lavapipe) read alike. The driver's own name and version string where the device has Vulkan 1.2.
void logChosenDevice(const Instance &inst, VkPhysicalDevice physical, const VkPhysicalDeviceProperties &props)
{
    const char *type = props.deviceType == VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU ? "discrete GPU"
        : props.deviceType == VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU            ? "integrated GPU"
        : props.deviceType == VK_PHYSICAL_DEVICE_TYPE_VIRTUAL_GPU               ? "virtual GPU"
        : props.deviceType == VK_PHYSICAL_DEVICE_TYPE_CPU                       ? "CPU"
                                                                                : "other";
    QByteArray driver = QByteArrayLiteral("(no driver properties)");
    auto getProperties2 = inst.loader.get<PFN_vkGetPhysicalDeviceProperties2>(inst.instance,
                                                                              "vkGetPhysicalDeviceProperties2");
    if (getProperties2 && props.apiVersion >= VK_API_VERSION_1_2) {
        VkPhysicalDeviceDriverProperties driverProps = {};
        driverProps.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DRIVER_PROPERTIES;
        VkPhysicalDeviceProperties2 props2 = {};
        props2.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2;
        props2.pNext = &driverProps;
        getProperties2(physical, &props2);
        driver = QByteArray(driverProps.driverName) + ' ' + QByteArray(driverProps.driverInfo);
    }
    qInfo("[VULKAN_DEVICE] %s (%s), Vulkan %u.%u.%u, driver %s (0x%08x), vendor 0x%04x device 0x%04x",
          props.deviceName, type, VK_API_VERSION_MAJOR(props.apiVersion), VK_API_VERSION_MINOR(props.apiVersion),
          VK_API_VERSION_PATCH(props.apiVersion), driver.trimmed().constData(), props.driverVersion, props.vendorID,
          props.deviceID);
}

// N3.2: each created device's facts (vulkanDeviceFacts), written on the GUI thread, read by any.
QMutex &g_factsMutex = *new QMutex;
QHash<quint64, QJsonObject> &g_deviceFacts = *new QHash<quint64, QJsonObject>;
// N3.4, harness only: the next devices made without independentBlend (setDeviceWithoutIndependentBlend).
QAtomicInt g_withoutIndependentBlend { 0 };
// D6 / N6.7 readiness (ABI 50), harness only: the next devices made as if the device offered no VK_EXT_mesh_shader
// (setDeviceWithoutMeshShader, the probe's negative control).
QAtomicInt g_withoutMeshShader { 0 };
// ABI 98, harness only: the same for what the upscalers ask for (setDeviceWithoutUpscalerExtensions).
QAtomicInt g_withoutUpscalerExtensions { 0 };
// ABI 88, harness only: the next devices made as if the graphics family had one queue (setDeviceWithOneGraphicsQueue).
QAtomicInt g_oneGraphicsQueue { 0 };

// Harness only: the next `left` calls of one kind fail, and how many have so far. Any thread.
struct ForcedFailures
{
    QAtomicInt left { 0 };
    QAtomicInteger<qint64> forced { 0 };

    void set(int count) { left.storeRelease(count > 0 ? count : 0); }
    bool take()
    {
        int now = left.loadAcquire();
        while (now > 0 && !left.testAndSetOrdered(now, now - 1))
            now = left.loadAcquire();
        if (now <= 0)
            return false;
        forced.fetchAndAddRelaxed(1);
        return true;
    }
    QJsonObject toJson() const
    {
        QJsonObject o;
        o.insert(QStringLiteral("remaining"), left.loadAcquire());
        o.insert(QStringLiteral("forced"), double(forced.loadRelaxed()));
        return o;
    }
};
// N3.6, checkpoint audit 11 M2: creations that fail as vkCreateDevice failing (setDeviceCreateFailures).
ForcedFailures g_createFailures;
// ABI 90: lists of extensions that fail, and answers of one that say it grew (setExtensionListFailures).
ForcedFailures g_listFailures;
ForcedFailures g_listsIncomplete;

// A list of the loader's or a driver's, asked in two calls: how many, then the entries. VK_INCOMPLETE says it grew between
// them (an overlay's layer may add an extension), so it is asked again, three times in all; after that what was given is
// taken, every entry of it being true. Any other result leaves `entries` empty.
template <typename Entry, typename Enumerate>
VkResult enumerated(Enumerate enumerate, QList<Entry> *entries)
{
    VkResult result = VK_INCOMPLETE;
    for (int attempt = 0; attempt < 3 && result == VK_INCOMPLETE; ++attempt) {
        uint32_t n = 0;
        entries->clear();
        result = enumerate(&n, nullptr);
        if (result != VK_SUCCESS || !n)
            return result;
        entries->resize(qsizetype(n));
        result = enumerate(&n, entries->data());
        if (result != VK_SUCCESS && result != VK_INCOMPLETE) {
            entries->clear();
            return result;
        }
        entries->resize(qsizetype(n));
    }
    return VK_SUCCESS;
}

template <typename Enumerate>
VkResult extensionNames(Enumerate enumerate, QByteArrayList *names)
{
    names->clear();
    if (g_listFailures.take())
        return VK_ERROR_OUT_OF_HOST_MEMORY;
    QList<VkExtensionProperties> properties;
    const VkResult result = enumerated(
        [&enumerate](uint32_t *n, VkExtensionProperties *out) {
            const VkResult given = enumerate(n, out);
            return out && given == VK_SUCCESS && g_listsIncomplete.take() ? VK_INCOMPLETE : given;
        },
        &properties);
    for (const VkExtensionProperties &p : properties)
        names->append(QByteArray(p.extensionName));
    return result;
}

// The loader's own (`layer` null) or one layer's.
VkResult instanceExtensions(const Loader &loader, const char *layer, QByteArrayList *names)
{
    auto enumerate = loader.get<PFN_vkEnumerateInstanceExtensionProperties>(
        nullptr, "vkEnumerateInstanceExtensionProperties");
    if (!enumerate)
        return VK_ERROR_INITIALIZATION_FAILED;
    return extensionNames([enumerate, layer](uint32_t *n, VkExtensionProperties *out) { return enumerate(layer, n, out); },
                          names);
}

bool layerAvailable(const Loader &loader, const char *name)
{
    auto enumerate = loader.get<PFN_vkEnumerateInstanceLayerProperties>(nullptr,
                                                                         "vkEnumerateInstanceLayerProperties");
    if (!enumerate)
        return false;
    QList<VkLayerProperties> layers;
    enumerated([enumerate](uint32_t *n, VkLayerProperties *out) { return enumerate(n, out); }, &layers);
    for (const VkLayerProperties &p : layers) {
        if (std::strcmp(p.layerName, name) == 0)
            return true;
    }
    return false;
}

QList<const char *> pointers(const QByteArrayList &list)
{
    QList<const char *> v;
    v.reserve(list.size());
    for (const QByteArray &s : list)
        v.append(s.constData());
    return v;
}

bool createVkInstance(Instance *inst, bool wantValidation, bool wantShaderAccesses, QByteArrayList *extensionsOut,
                      QByteArrayList *layersOut, QJsonObject *o)
{
    auto createInstance = inst->loader.get<PFN_vkCreateInstance>(nullptr, "vkCreateInstance");
    if (!createInstance) {
        o->insert(QStringLiteral("error"), QStringLiteral("the loader has no vkCreateInstance"));
        return false;
    }
    QByteArrayList available;
    const VkResult listed = instanceExtensions(inst->loader, nullptr, &available);
    if (listed != VK_SUCCESS) {
        o->insert(QStringLiteral("error"), QStringLiteral("the instance's extension list: ") + vkResultName(listed));
        return false;
    }
#ifdef Q_OS_LINUX
    inst->qpa = QGuiApplication::platformName();
    QByteArray windowSurface;
    if (inst->qpa == QStringLiteral("xcb"))
        windowSurface = QByteArrayLiteral("VK_KHR_xcb_surface");
    else if (inst->qpa == QStringLiteral("wayland") || inst->qpa == QStringLiteral("wayland-egl"))
        windowSurface = QByteArrayLiteral("VK_KHR_wayland_surface");
    else {
        o->insert(QStringLiteral("error"), QStringLiteral("unsupported Linux Vulkan QPA: %1").arg(inst->qpa));
        return false;
    }
#else
    const QByteArray windowSurface = QByteArrayLiteral("VK_KHR_win32_surface");
#endif
    // Without these no window of Qt's gets a surface: refused here, with the reason, while the start can still turn to
    // OpenGL, and not at the first window.
    QByteArrayList wanted = { QByteArrayLiteral("VK_KHR_surface"), windowSurface };
    for (const QByteArray &w : wanted) {
        if (!available.contains(w)) {
            o->insert(QStringLiteral("error"), QStringLiteral("the Vulkan loader offers no ") + QString::fromLatin1(w));
            return false;
        }
    }
    wanted += QRhiVulkanInitParams::preferredInstanceExtensions();
    wanted.append(QByteArrayLiteral("VK_EXT_debug_utils"));
    QByteArrayList extensions;
    QByteArrayList missing;
    for (const QByteArray &w : wanted) {
        if (extensions.contains(w))
            continue;
        if (available.contains(w))
            extensions.append(w);
        else
            missing.append(w);
    }

    // The upscalers' instance extensions (upscalers.h): enabled where the loader offers them, never required.
    for (const QByteArray &w : upscalerInstanceExtensions()) {
        if (!extensions.contains(w) && available.contains(w))
            extensions.append(w);
    }

    QByteArrayList layers;
    bool syncValidation = false;
    bool shaderAccesses = false;
    QString validation;
    if (!wantValidation) {
        validation = QStringLiteral("not requested");
    } else if (!layerAvailable(inst->loader, kValidationLayer)) {
        validation = QStringLiteral("requested, but the layer is not installed");
    } else {
        layers.append(QByteArray(kValidationLayer));
        QByteArrayList layerExtensions; // a list that fails is empty: said below as not offered
        instanceExtensions(inst->loader, kValidationLayer, &layerExtensions);
        if (layerExtensions.contains(QByteArrayLiteral("VK_EXT_validation_features"))) {
            extensions.append(QByteArrayLiteral("VK_EXT_validation_features"));
            syncValidation = true;
            validation = QStringLiteral("enabled with synchronisation validation");
        } else {
            validation = QStringLiteral("enabled without synchronisation validation "
                                        "(the layer offers no VK_EXT_validation_features)");
        }
#ifdef VK_EXT_layer_settings
        if (wantShaderAccesses && syncValidation
            && layerExtensions.contains(QByteArrayLiteral("VK_EXT_layer_settings"))) {
            extensions.append(QByteArrayLiteral("VK_EXT_layer_settings"));
            shaderAccesses = true;
        }
#endif
    }
    QString shaderAccessesNote;
    if (!wantShaderAccesses)
        shaderAccessesNote = QStringLiteral("not requested");
    else if (shaderAccesses)
        shaderAccessesNote = QStringLiteral("enabled (syncval_shader_accesses_heuristic)");
    else
        shaderAccessesNote = QStringLiteral("requested, but synchronisation validation or VK_EXT_layer_settings is "
                                            "unavailable");
    const bool debugUtils = extensions.contains(QByteArrayLiteral("VK_EXT_debug_utils"));

    const QList<const char *> extensionPtrs = pointers(extensions);
    const QList<const char *> layerPtrs = pointers(layers);
    VkApplicationInfo app = {};
    app.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO;
    app.pApplicationName = "srpss-native-core";
    app.apiVersion = VK_API_VERSION_1_2; // D6's baseline
    VkDebugUtilsMessengerCreateInfoEXT messengerInfo = {};
    messengerInfo.sType = VK_STRUCTURE_TYPE_DEBUG_UTILS_MESSENGER_CREATE_INFO_EXT;
    messengerInfo.messageSeverity = VK_DEBUG_UTILS_MESSAGE_SEVERITY_INFO_BIT_EXT
        | VK_DEBUG_UTILS_MESSAGE_SEVERITY_WARNING_BIT_EXT | VK_DEBUG_UTILS_MESSAGE_SEVERITY_ERROR_BIT_EXT;
    messengerInfo.messageType = VK_DEBUG_UTILS_MESSAGE_TYPE_GENERAL_BIT_EXT
        | VK_DEBUG_UTILS_MESSAGE_TYPE_VALIDATION_BIT_EXT | VK_DEBUG_UTILS_MESSAGE_TYPE_PERFORMANCE_BIT_EXT;
    messengerInfo.pfnUserCallback = debugCallback;
    messengerInfo.pUserData = &inst->stats;
    const VkValidationFeatureEnableEXT enables[] = { VK_VALIDATION_FEATURE_ENABLE_SYNCHRONIZATION_VALIDATION_EXT };
    VkValidationFeaturesEXT validationFeatures = {};
    validationFeatures.sType = VK_STRUCTURE_TYPE_VALIDATION_FEATURES_EXT;
    validationFeatures.enabledValidationFeatureCount = 1;
    validationFeatures.pEnabledValidationFeatures = enables;

    VkInstanceCreateInfo ci = {};
    ci.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO;
    ci.pApplicationInfo = &app;
    ci.enabledExtensionCount = uint32_t(extensionPtrs.size());
    ci.ppEnabledExtensionNames = extensionPtrs.isEmpty() ? nullptr : extensionPtrs.constData();
    ci.enabledLayerCount = uint32_t(layerPtrs.size());
    ci.ppEnabledLayerNames = layerPtrs.isEmpty() ? nullptr : layerPtrs.constData();
    // The chained messenger sees vkCreateInstance and vkDestroyInstance themselves.
    const void **tail = &ci.pNext;
    if (debugUtils) {
        *tail = &messengerInfo;
        tail = &messengerInfo.pNext;
    }
    if (syncValidation) {
        *tail = &validationFeatures;
        tail = &validationFeatures.pNext;
    }
#ifdef VK_EXT_layer_settings
    // The layer's shader-access hazard checks are off by default (the layer says the heuristic can report false
    // positives); a harness proving barriers between compute passes needs them on to see a missing barrier at all.
    const VkBool32 shaderAccessesOn = VK_TRUE;
    VkLayerSettingEXT shaderAccessesSetting = {};
    shaderAccessesSetting.pLayerName = kValidationLayer;
    shaderAccessesSetting.pSettingName = "syncval_shader_accesses_heuristic";
    shaderAccessesSetting.type = VK_LAYER_SETTING_TYPE_BOOL32_EXT;
    shaderAccessesSetting.valueCount = 1;
    shaderAccessesSetting.pValues = &shaderAccessesOn;
    VkLayerSettingsCreateInfoEXT layerSettings = {};
    layerSettings.sType = VK_STRUCTURE_TYPE_LAYER_SETTINGS_CREATE_INFO_EXT;
    layerSettings.settingCount = 1;
    layerSettings.pSettings = &shaderAccessesSetting;
    if (shaderAccesses) {
        *tail = &layerSettings;
        tail = &layerSettings.pNext;
    }
#endif

    const VkResult created = createInstance(&ci, nullptr, &inst->instance);
    o->insert(QStringLiteral("api_version"), QStringLiteral("1.2"));
    o->insert(QStringLiteral("extensions"), byteArrayList(extensions));
    o->insert(QStringLiteral("extensions_missing"), byteArrayList(missing));
    o->insert(QStringLiteral("layers"), byteArrayList(layers));
    o->insert(QStringLiteral("validation"), validation);
    o->insert(QStringLiteral("validation_layer_loaded"), !layers.isEmpty());
    o->insert(QStringLiteral("synchronisation_validation"), syncValidation);
    o->insert(QStringLiteral("synchronisation_shader_accesses"), shaderAccesses);
    o->insert(QStringLiteral("synchronisation_shader_accesses_note"), shaderAccessesNote);
    *extensionsOut = extensions;
    *layersOut = layers;
    if (created != VK_SUCCESS) {
        inst->instance = VK_NULL_HANDLE;
        o->insert(QStringLiteral("error"), QStringLiteral("vkCreateInstance: ") + vkResultName(created));
        return false;
    }
    inst->destroyInstance = inst->loader.get<PFN_vkDestroyInstance>(inst->instance, "vkDestroyInstance");
    if (debugUtils) {
        auto createMessenger = inst->loader.get<PFN_vkCreateDebugUtilsMessengerEXT>(
            inst->instance, "vkCreateDebugUtilsMessengerEXT");
        inst->destroyMessenger = inst->loader.get<PFN_vkDestroyDebugUtilsMessengerEXT>(
            inst->instance, "vkDestroyDebugUtilsMessengerEXT");
        messengerInfo.pNext = nullptr;
        if (createMessenger)
            createMessenger(inst->instance, &messengerInfo, nullptr, &inst->messenger);
    }
    o->insert(QStringLiteral("messenger"), inst->messenger != VK_NULL_HANDLE);
    return true;
}

// The physical device the module's devices are made on: the first discrete one, else the first.
bool selectPhysical(const Instance &inst, VkPhysicalDevice *physical, VkPhysicalDeviceProperties *props, QString *error)
{
    auto enumerate = inst.loader.get<PFN_vkEnumeratePhysicalDevices>(inst.instance, "vkEnumeratePhysicalDevices");
    auto properties = inst.loader.get<PFN_vkGetPhysicalDeviceProperties>(inst.instance,
                                                                         "vkGetPhysicalDeviceProperties");
    if (!enumerate || !properties) {
        *error = QStringLiteral("physical-device query entry point is missing");
        return false;
    }
    QList<VkPhysicalDevice> devices;
    const VkResult result = enumerated(
        [enumerate, &inst](uint32_t *n, VkPhysicalDevice *out) { return enumerate(inst.instance, n, out); }, &devices);
    if (devices.isEmpty()) {
        *error = QStringLiteral("no physical device: ") + vkResultName(result);
        return false;
    }
    *physical = devices.first();
    for (VkPhysicalDevice device : devices) {
        properties(device, props);
        if (props->deviceType == VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU) {
            *physical = device;
            return true;
        }
    }
    properties(*physical, props);
    return true;
}

bool queueFamilies(const Instance &inst, VkPhysicalDevice physical, QList<VkQueueFamilyProperties> *families,
                   QString *error)
{
    auto query = inst.loader.get<PFN_vkGetPhysicalDeviceQueueFamilyProperties>(
        inst.instance, "vkGetPhysicalDeviceQueueFamilyProperties");
    if (!query) {
        *error = QStringLiteral("vkGetPhysicalDeviceQueueFamilyProperties is missing");
        return false;
    }
    uint32_t n = 0;
    query(physical, &n, nullptr);
    families->resize(qsizetype(n));
    if (n)
        query(physical, &n, families->data());
    families->resize(qsizetype(n));
    return true;
}

// What a device is made on.
struct DeviceChoice
{
    VkPhysicalDevice physical = VK_NULL_HANDLE;
    VkPhysicalDeviceProperties props = {};
    QList<VkQueueFamilyProperties> families;
    uint32_t family = 0;
};

#ifdef Q_OS_WIN
// Kind::Default: the physical device windows run on and its first family with graphics and Win32 present.
bool chooseDevice(const Instance &inst, const DeviceAdmission &, DeviceChoice *choice, QString *error)
{
    auto win32Present = inst.loader.get<PfnWin32PresentationSupport>(
        inst.instance, "vkGetPhysicalDeviceWin32PresentationSupportKHR");
    if (!win32Present) {
        *error = QStringLiteral("vkGetPhysicalDeviceWin32PresentationSupportKHR is missing");
        return false;
    }
    if (!selectPhysical(inst, &choice->physical, &choice->props, error)
        || !queueFamilies(inst, choice->physical, &choice->families, error))
        return false;
    for (qsizetype f = 0; f < choice->families.size(); ++f) {
        if ((choice->families[f].queueFlags & VK_QUEUE_GRAPHICS_BIT)
            && win32Present(choice->physical, uint32_t(f)) == VK_TRUE) {
            choice->family = uint32_t(f);
            return true;
        }
    }
    *error = QStringLiteral("no queue family with graphics and Win32 present");
    return false;
}
#else
// The admitted device and family, while they are what was admitted.
bool chooseDevice(const Instance &inst, const DeviceAdmission &admission, DeviceChoice *choice, QString *error)
{
    const bool window = admission.kind == DeviceAdmission::Kind::WindowSurface;
    if (admission.kind == DeviceAdmission::Kind::Default || !admission.physicalDevice || admission.qpa != inst.qpa
        || admission.instance != quint64(reinterpret_cast<quintptr>(inst.instance))
        || window != (admission.surface != 0) || window != (admission.generation != 0)) {
        *error = QStringLiteral("Linux device creation requires a current admission on this process instance");
        return false;
    }
    auto properties = inst.loader.get<PFN_vkGetPhysicalDeviceProperties>(inst.instance, "vkGetPhysicalDeviceProperties");
    if (!properties) {
        *error = QStringLiteral("vkGetPhysicalDeviceProperties is missing");
        return false;
    }
    choice->physical = reinterpret_cast<VkPhysicalDevice>(quintptr(admission.physicalDevice));
    choice->family = admission.family;
    properties(choice->physical, &choice->props);
    if (!queueFamilies(inst, choice->physical, &choice->families, error))
        return false;
    if (qsizetype(choice->family) >= choice->families.size() || !choice->families[choice->family].queueCount
        || !(choice->families[choice->family].queueFlags & VK_QUEUE_GRAPHICS_BIT)
        || choice->props.apiVersion < VK_API_VERSION_1_2) {
        *error = QStringLiteral("Linux admitted device/family no longer meets the Vulkan 1.2 graphics requirement");
        return false;
    }
    return true;
}
#endif

void destroyInstanceObjects(Instance *inst, QJsonArray *steps)
{
    upscalerForgetDevices(); // a question of NGX's still running on this instance ends first
    if (inst->adopted) {
        inst->adopted->destroy(); // an adopted VkInstance is not destroyed by Qt
        inst->adopted.reset();
        steps->append(QStringLiteral("adopting QVulkanInstance destroyed"));
    }
    if (inst->messenger != VK_NULL_HANDLE && inst->destroyMessenger) {
        inst->destroyMessenger(inst->instance, inst->messenger, nullptr);
        inst->messenger = VK_NULL_HANDLE;
        steps->append(QStringLiteral("vkDestroyDebugUtilsMessengerEXT"));
    }
    if (inst->instance != VK_NULL_HANDLE && inst->destroyInstance) {
        inst->destroyInstance(inst->instance, nullptr);
        inst->instance = VK_NULL_HANDLE;
        steps->append(QStringLiteral("vkDestroyInstance"));
    }
}

} // namespace

QByteArray vulkanInstanceCreateJson(bool validation, bool shaderAccesses)
{
    QJsonObject root;
    if (g_instance) {
        root.insert(QStringLiteral("ok"), false);
        root.insert(QStringLiteral("error"), QStringLiteral("the process instance exists already"));
        return QJsonDocument(root).toJson(QJsonDocument::Compact);
    }
    auto inst = std::make_unique<Instance>();
    QString error;
    if (!inst->loader.load(&error)) {
        root.insert(QStringLiteral("ok"), false);
        root.insert(QStringLiteral("error"), error);
        return QJsonDocument(root).toJson(QJsonDocument::Compact);
    }
    QByteArrayList extensions;
    QByteArrayList layers;
    QJsonObject created;
    bool ok = createVkInstance(inst.get(), validation, shaderAccesses, &extensions, &layers, &created);
    if (ok) {
        inst->validationLoaded = !layers.isEmpty();
        // Adopt: the exact lists we enabled (Qt does not query an adopted instance) and the API version, without which
        // QRhi treats the device as Vulkan 1.0 (facts A3, A4).
        inst->adopted.reset(new QVulkanInstance);
        inst->adopted->setVkInstance(inst->instance);
        inst->adopted->setApiVersion(QVersionNumber(1, 2));
        inst->adopted->setLayers(layers);
        inst->adopted->setExtensions(extensions);
        if (!inst->adopted->create()) {
            created.insert(QStringLiteral("error"), QStringLiteral("QVulkanInstance::create (adopting) failed "
                                                                   "(VkResult %1)")
                                                        .arg(int(inst->adopted->errorCode())));
            ok = false;
        } else {
            QJsonObject adopted;
            adopted.insert(QStringLiteral("same_vk_instance"), inst->adopted->vkInstance() == inst->instance);
            adopted.insert(QStringLiteral("api_version"), inst->adopted->apiVersion().toString());
            adopted.insert(QStringLiteral("layers"), byteArrayList(inst->adopted->layers()));
            created.insert(QStringLiteral("adopted"), adopted);
        }
    }
    root.insert(QStringLiteral("instance"), created);
    root.insert(QStringLiteral("validation_layer_loaded"), created.value(QStringLiteral("validation_layer_loaded")));
    root.insert(QStringLiteral("ok"), ok);
    if (!ok) {
        QJsonArray steps;
        destroyInstanceObjects(inst.get(), &steps);
        root.insert(QStringLiteral("cleanup"), steps);
        return QJsonDocument(root).toJson(QJsonDocument::Compact);
    }
    g_instance = inst.release();
    // NGX's question about the device the windows will run on, on a thread of its own from now (upscalers.h): the first
    // window finds the answer there, or waits for what is left of it.
    VkPhysicalDevice physical = VK_NULL_HANDLE;
    VkPhysicalDeviceProperties props = {};
    if (selectPhysical(*g_instance, &physical, &props, &error))
        upscalerAskDevice(quint64(reinterpret_cast<quintptr>(g_instance->instance)),
                          quint64(reinterpret_cast<quintptr>(physical)), props.vendorID);
    return QJsonDocument(root).toJson(QJsonDocument::Compact);
}

QByteArray vulkanInstanceDestroyJson()
{
    QJsonObject root;
    if (!g_instance) {
        root.insert(QStringLiteral("ok"), false);
        root.insert(QStringLiteral("error"), QStringLiteral("no process instance"));
        return QJsonDocument(root).toJson(QJsonDocument::Compact);
    }
    keepWindowDevicesJson(0); // ABI 88: the devices no window has
    const int live = g_instance->liveDevices.loadRelaxed();
    if (live != 0) {
        root.insert(QStringLiteral("ok"), false);
        root.insert(QStringLiteral("error"), QStringLiteral("%1 device(s) still live: windows and hidden hosts go "
                                                            "first, then their devices, then the instance")
                                                 .arg(live));
        return QJsonDocument(root).toJson(QJsonDocument::Compact);
    }
    g_instance->stats.setPhase(QStringLiteral("instance teardown"));
    QJsonArray steps;
    destroyInstanceObjects(g_instance, &steps);
    root.insert(QStringLiteral("steps"), steps);
    root.insert(QStringLiteral("messages"), g_instance->stats.toJson());
    root.insert(QStringLiteral("ok"), true);
    delete g_instance; // the loader reference (FreeLibrary) goes with it
    g_instance = nullptr;
    return QJsonDocument(root).toJson(QJsonDocument::Compact);
}

bool vulkanInstanceExists()
{
    return g_instance != nullptr;
}

QVulkanInstance *processVulkanInstance()
{
    return g_instance ? g_instance->adopted.get() : nullptr;
}

void vulkanSetPhase(const QString &phase)
{
    if (g_instance)
        g_instance->stats.setPhase(phase);
}

int vulkanLiveDevices()
{
    return g_instance ? g_instance->liveDevices.loadRelaxed() : 0;
}

#ifdef Q_OS_LINUX
namespace {

bool linuxAdmissionThread(QString *error)
{
    if (!QCoreApplication::instance() || QThread::currentThread() != QCoreApplication::instance()->thread()) {
        *error = QStringLiteral("Linux Vulkan surface admission runs on the GUI thread");
        return false;
    }
    if (!g_instance || !g_instance->adopted) {
        *error = QStringLiteral("no Vulkan process instance for Linux admission");
        return false;
    }
    return true;
}

DeviceAdmission linuxAdmission(VkPhysicalDevice physical, quint32 family, DeviceAdmission::Kind kind)
{
    DeviceAdmission value;
    value.kind = kind;
    value.instance = quint64(reinterpret_cast<quintptr>(g_instance->instance));
    value.physicalDevice = quint64(reinterpret_cast<quintptr>(physical));
    value.family = family;
    value.qpa = g_instance->qpa;
    return value;
}

} // namespace

bool prepareLinuxVulkanWindow(QQuickWindow *window, QString *error)
{
    if (!linuxAdmissionThread(error))
        return false;
    if (!window || window->handle() || window->isSceneGraphInitialized() || window->rhi() || window->isVisible()) {
        *error = QStringLiteral("Linux Vulkan window is admitted before platform creation, first show or scene graph");
        return false;
    }
    if (window->vulkanInstance() && window->vulkanInstance() != g_instance->adopted.get()) {
        *error = QStringLiteral("Linux Vulkan window already uses another instance");
        return false;
    }
    window->setSurfaceType(QSurface::VulkanSurface);
    window->setVulkanInstance(g_instance->adopted.get());
    window->create();
    if (!window->handle()) {
        *error = QStringLiteral("Linux Vulkan platform window creation produced no handle");
        return false;
    }
    return true;
}

bool admitLinuxVulkanWindow(QQuickWindow *window, quint64 generation, const DeviceAdmission *expected,
                            DeviceAdmission *out, QString *error)
{
    *out = {};
    if (!linuxAdmissionThread(error))
        return false;
    if (!window || !generation || !window->handle() || window->surfaceType() != QSurface::VulkanSurface
        || window->vulkanInstance() != g_instance->adopted.get() || QGuiApplication::platformName() != g_instance->qpa) {
        *error = QStringLiteral("Linux Vulkan admission requires this instance, QPA and an actual Vulkan platform window");
        return false;
    }
    const VkInstance instance = g_instance->instance;
    const bool xcb = g_instance->qpa == QStringLiteral("xcb");
    const char *platformPresent = xcb ? "vkGetPhysicalDeviceXcbPresentationSupportKHR"
                                      : "vkGetPhysicalDeviceWaylandPresentationSupportKHR";
    const char *platformCreate = xcb ? "vkCreateXcbSurfaceKHR" : "vkCreateWaylandSurfaceKHR";
    auto support = g_instance->loader.get<PFN_vkGetPhysicalDeviceSurfaceSupportKHR>(instance, "vkGetPhysicalDeviceSurfaceSupportKHR");
    if (!support || !g_instance->loader.get<PFN_vkVoidFunction>(instance, platformPresent)
        || !g_instance->loader.get<PFN_vkVoidFunction>(instance, platformCreate)) {
        *error = QStringLiteral("required Linux generic/platform Vulkan surface entry point is missing");
        return false;
    }
    const VkSurfaceKHR surface = QVulkanInstance::surfaceForWindow(window);
    if (surface == VK_NULL_HANDLE) {
        *error = QStringLiteral("Qt produced no actual Linux Vulkan surface");
        return false;
    }
    VkPhysicalDevice physical = VK_NULL_HANDLE;
    if (expected) {
        if (expected->kind != DeviceAdmission::Kind::WindowSurface || !expected->physicalDevice
            || expected->instance != quint64(reinterpret_cast<quintptr>(instance)) || expected->qpa != g_instance->qpa
            || generation <= expected->generation) {
            *error = QStringLiteral("Linux Vulkan recreation has stale instance, QPA or surface generation");
            return false;
        }
        physical = reinterpret_cast<VkPhysicalDevice>(quintptr(expected->physicalDevice));
    } else {
        VkPhysicalDeviceProperties properties = {};
        if (!selectPhysical(*g_instance, &physical, &properties, error))
            return false;
    }
    QList<VkQueueFamilyProperties> families;
    if (!queueFamilies(*g_instance, physical, &families, error))
        return false;
    for (qsizetype f = 0; f < families.size(); ++f) {
        if (expected && quint32(f) != expected->family)
            continue;
        if (!(families[f].queueFlags & VK_QUEUE_GRAPHICS_BIT) || !families[f].queueCount)
            continue;
        VkBool32 supported = VK_FALSE;
        const VkResult result = support(physical, uint32_t(f), surface, &supported);
        if (result != VK_SUCCESS) {
            *error = QStringLiteral("vkGetPhysicalDeviceSurfaceSupportKHR: %1").arg(vkResultName(result));
            return false;
        }
        // Qt 6.12.1 alone accepts missing functions and ignores the generic result: both are checked above.
        if (supported != VK_TRUE || !g_instance->adopted->supportsPresent(physical, uint32_t(f), window))
            continue;
        *out = linuxAdmission(physical, quint32(f), DeviceAdmission::Kind::WindowSurface);
        out->surface = quint64(reinterpret_cast<quintptr>(surface));
        out->generation = generation;
        out->valid = true;
        return true;
    }
    *error = QStringLiteral("no admitted nonempty Linux graphics+present family on the selected device/surface");
    return false;
}

bool admitDevice(DeviceAdmission *out, QString *error)
{
    *out = {};
    if (!linuxAdmissionThread(error))
        return false;
    VkPhysicalDevice physical = VK_NULL_HANDLE;
    VkPhysicalDeviceProperties properties = {};
    QList<VkQueueFamilyProperties> families;
    if (!selectPhysical(*g_instance, &physical, &properties, error)
        || !queueFamilies(*g_instance, physical, &families, error))
        return false;
    for (qsizetype f = 0; f < families.size(); ++f) {
        if ((families[f].queueFlags & VK_QUEUE_GRAPHICS_BIT) && families[f].queueCount) {
            *out = linuxAdmission(physical, quint32(f), DeviceAdmission::Kind::GraphicsOnly);
            out->valid = true;
            return true;
        }
    }
    *error = QStringLiteral("no nonempty Linux graphics family for the offscreen host");
    return false;
}

#else

bool admitDevice(DeviceAdmission *out, QString *)
{
    *out = {};
    out->valid = true; // Kind::Default: the device's creation chooses, or says why it cannot
    return true;
}

#endif

std::unique_ptr<VulkanDevice> VulkanDevice::create(const DeviceAdmission &admission, QString *error)
{
    if (!g_instance || !g_instance->adopted) {
        *error = QStringLiteral("no Vulkan process instance: create it before a Vulkan host (D6 point 1)");
        return {};
    }
    if (!admission.valid) {
        *error = QStringLiteral("no valid admission: a window's surface went, and its device waits for the next one");
        return {};
    }
    Instance *inst = g_instance;
    const VkInstance vk = inst->instance;
    auto getFeatures2 = inst->loader.get<PFN_vkGetPhysicalDeviceFeatures2>(vk, "vkGetPhysicalDeviceFeatures2");
    auto enumerateDeviceExtensions = inst->loader.get<PFN_vkEnumerateDeviceExtensionProperties>(
        vk, "vkEnumerateDeviceExtensionProperties");
    auto createDevice = inst->loader.get<PFN_vkCreateDevice>(vk, "vkCreateDevice");
    if (!getFeatures2 || !enumerateDeviceExtensions || !createDevice) {
        *error = QStringLiteral("an instance entry point is missing");
        return {};
    }

    DeviceChoice choice;
    if (!chooseDevice(*inst, admission, &choice, error))
        return {};
    const VkPhysicalDevice physDev = choice.physical;
    const VkPhysicalDeviceProperties &props = choice.props;
    const QList<VkQueueFamilyProperties> &families = choice.families;
    const uint32_t familyCount = uint32_t(families.size());
    const uint32_t family = choice.family;
    logChosenDevice(*inst, physDev, props);

    // A list that failed refuses the device with its reason: made without it, the device would lack whatever Qt and the
    // modes ask for, and say so only where something later misses it.
    QByteArrayList available;
    const VkResult listed = extensionNames(
        [enumerateDeviceExtensions, physDev](uint32_t *n, VkExtensionProperties *out) {
            return enumerateDeviceExtensions(physDev, nullptr, n, out);
        },
        &available);
    if (listed != VK_SUCCESS) {
        *error = QStringLiteral("the device's extension list: ") + vkResultName(listed);
        return {};
    }
    // Qt's imported-device contract asks for this one, for a host without a window too.
    if (!available.contains(QByteArrayLiteral("VK_KHR_swapchain"))) {
        *error = QStringLiteral("the device offers no VK_KHR_swapchain");
        return {};
    }
    QByteArrayList wanted = QRhiVulkanInitParams::preferredExtensionsForImportedDevice();
    if (!wanted.contains(QByteArrayLiteral("VK_KHR_swapchain")))
        wanted.append(QByteArrayLiteral("VK_KHR_swapchain"));
    wanted.append(QByteArrayLiteral("VK_EXT_device_fault")); // Qt's own device enables it; QRhi claims it on import
    wanted.append(QByteArrayLiteral("VK_KHR_compute_shader_derivatives")); // ABI 97: FSR's compute shaders use it
    QByteArrayList extensions;
    for (const QByteArray &w : wanted) {
        if (!extensions.contains(w) && available.contains(w))
            extensions.append(w);
    }
    // The upscalers' device extensions (upscalers.h), where the device offers them: absent, DLSS is only unavailable,
    // and says which are missing (upscaleDeviceKnown below).
    QByteArrayList upscalersLack;
    for (const QByteArray &w : upscalerDeviceExtensions(quint64(reinterpret_cast<quintptr>(vk)),
                                                        quint64(reinterpret_cast<quintptr>(physDev)), props.vendorID)) {
        if (!available.contains(w) || g_withoutUpscalerExtensions.loadAcquire() != 0)
            upscalersLack.append(w);
        else if (!extensions.contains(w))
            extensions.append(w);
    }

    // D6 / N6.7 readiness (ABI 50; capability plumbing only, no mesh-shader pipeline): VK_EXT_mesh_shader is probed on
    // the selected device, its features and properties queried, and the extension enabled with the supported meshShader
    // and taskShader bits only (the multiview, fragment-shading-rate and query bits stay off: they need features this
    // device is not asked for). A device without it starts exactly as before. Its dependency VK_KHR_spirv_1_4 is core
    // from Vulkan 1.2, so a device below 1.2 is reported unavailable rather than given a second extension.
    const QByteArray meshName = QByteArrayLiteral("VK_EXT_mesh_shader");
    const bool meshAbsentForced = g_withoutMeshShader.loadAcquire() != 0;
    const bool meshAdvertised = available.contains(meshName);
    const bool meshOffered = meshAdvertised && !meshAbsentForced;
    const bool deviceApi12 = VK_API_VERSION_MAJOR(props.apiVersion) > 1
        || (VK_API_VERSION_MAJOR(props.apiVersion) == 1 && VK_API_VERSION_MINOR(props.apiVersion) >= 2);
    auto getProperties2 = inst->loader.get<PFN_vkGetPhysicalDeviceProperties2>(vk, "vkGetPhysicalDeviceProperties2");
    QString meshWhy;
    if (!meshAdvertised)
        meshWhy = QStringLiteral("the device does not offer VK_EXT_mesh_shader");
    else if (meshAbsentForced)
        meshWhy = QStringLiteral("VK_EXT_mesh_shader treated as absent (the harness's control, device_without_mesh_shader)");
    else if (!deviceApi12)
        meshWhy = QStringLiteral("the device's Vulkan version is below 1.2 (VK_EXT_mesh_shader needs VK_KHR_spirv_1_4)");
    const bool meshProbed = meshOffered && deviceApi12;
    VkPhysicalDeviceMeshShaderFeaturesEXT mesh = {};
    mesh.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MESH_SHADER_FEATURES_EXT;
    VkPhysicalDeviceMeshShaderPropertiesEXT meshProps = {};
    meshProps.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MESH_SHADER_PROPERTIES_EXT;
    bool meshPropsRead = false;
    if (meshProbed && getProperties2) {
        VkPhysicalDeviceProperties2 p2 = {};
        p2.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2;
        p2.pNext = &meshProps;
        getProperties2(physDev, &p2);
        meshPropsRead = true;
    }

    // Qt's feature set (facts A6.2): every supported feature of the structures API 1.2 chains, plus the feature
    // structures of the extensions we enable, robustBufferAccess off. The query's output is the create's input.
    VkPhysicalDeviceVulkan11Features f11 = {};
    f11.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_1_FEATURES;
    VkPhysicalDeviceVulkan12Features f12 = {};
    f12.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES;
    VkPhysicalDeviceFragmentShadingRateFeaturesKHR fsr = {};
    fsr.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FRAGMENT_SHADING_RATE_FEATURES_KHR;
    VkPhysicalDeviceVertexAttributeDivisorFeaturesEXT divisor = {};
    divisor.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VERTEX_ATTRIBUTE_DIVISOR_FEATURES_EXT;
    VkPhysicalDeviceFaultFeaturesEXT fault = {};
    fault.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FAULT_FEATURES_EXT;
    VkPhysicalDeviceComputeShaderDerivativesFeaturesKHR derivatives = {};
    derivatives.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_COMPUTE_SHADER_DERIVATIVES_FEATURES_KHR;
    VkPhysicalDeviceFeatures2 f2 = {};
    f2.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2;
    f2.pNext = &f11;
    f11.pNext = &f12;
    void **tail = &f12.pNext;
    if (extensions.contains(QByteArrayLiteral("VK_KHR_fragment_shading_rate"))) {
        *tail = &fsr;
        tail = &fsr.pNext;
    }
    if (extensions.contains(QByteArrayLiteral("VK_EXT_vertex_attribute_divisor"))) {
        *tail = &divisor;
        tail = &divisor.pNext;
    }
    if (extensions.contains(QByteArrayLiteral("VK_EXT_device_fault"))) {
        *tail = &fault;
        tail = &fault.pNext;
    }
    if (extensions.contains(QByteArrayLiteral("VK_KHR_compute_shader_derivatives"))) {
        *tail = &derivatives;
        tail = &derivatives.pNext;
    }
    void **meshLink = nullptr; // where the mesh structure hangs in the chain (unhooked when it is not enabled)
    if (meshProbed) {
        meshLink = tail;
        *tail = &mesh;
        tail = &mesh.pNext;
    }
    getFeatures2(physDev, &f2);
    f2.features.robustBufferAccess = VK_FALSE;
    if (g_withoutIndependentBlend.loadAcquire() != 0)
        f2.features.independentBlend = VK_FALSE; // N3.4, harness only: a device that lacks the feature (D17's control)
    // The mesh bits as queried (the facts report them), then the create's input: meshShader and taskShader as supported,
    // the rest off; the extension enabled only with meshShader (taskShader alone draws nothing).
    const VkPhysicalDeviceMeshShaderFeaturesEXT meshQueried = mesh;
    const bool meshEnable = meshProbed && meshQueried.meshShader == VK_TRUE;
    if (meshProbed && !meshEnable)
        meshWhy = QStringLiteral("VK_EXT_mesh_shader is offered but its meshShader feature is not supported");
    if (meshEnable) {
        mesh.multiviewMeshShader = VK_FALSE;
        mesh.primitiveFragmentShadingRateMeshShader = VK_FALSE;
        mesh.meshShaderQueries = VK_FALSE;
        extensions.append(meshName);
    } else if (meshLink) {
        *meshLink = mesh.pNext; // no feature structure of an extension the device is not created with
        tail = meshLink;
    }

    // N3.8 (D9 as built point 1): Qt's queue (index 0, priority 1.0) and, when the family has a second queue, the job
    // service's (index 1, priority 0.5: N0.6's layout, proved by N0.7). One queue: every upload in-frame.
    // ABI 88: then one for each prime thread, as far as the family goes: their QRhis wait on them and submit nothing.
    // ABI 88: a family with none to spare (AMD's and Intel's graphics family usually has one queue in all) leaves them to
    // the first other family that computes or, last, only copies: a pipeline is the device's, not a queue's.
    const float priorities[8] = { 1.0f, 0.5f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f };
    const float noPriority[8] = {};
    const uint32_t wantedPrimes = uint32_t(qBound(0, primeThreadsWanted(), 6));
    const uint32_t offered = g_oneGraphicsQueue.loadAcquire() ? 1u : families[family].queueCount;
    const uint32_t queueCount = qMin(offered, 2u + wantedPrimes);
    uint32_t primeFamily = family, firstPrimeQueue = 2, primeQueues = queueCount > 2 ? queueCount - 2 : 0;
    for (const VkQueueFlags kind : { VkQueueFlags(VK_QUEUE_COMPUTE_BIT), VkQueueFlags(VK_QUEUE_TRANSFER_BIT) }) {
        for (uint32_t f = 0; !primeQueues && f < familyCount; ++f) {
            if (f == family || !(families[f].queueFlags & kind) || !families[f].queueCount)
                continue;
            primeFamily = f;
            firstPrimeQueue = 0;
            primeQueues = qMin(families[f].queueCount, wantedPrimes);
        }
    }
    VkDeviceQueueCreateInfo queueInfos[2] = {};
    queueInfos[0].sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO;
    queueInfos[0].queueFamilyIndex = family;
    queueInfos[0].queueCount = queueCount;
    queueInfos[0].pQueuePriorities = priorities;
    queueInfos[1].sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO;
    queueInfos[1].queueFamilyIndex = primeFamily;
    queueInfos[1].queueCount = primeQueues;
    queueInfos[1].pQueuePriorities = noPriority;
    const QList<const char *> extensionPtrs = pointers(extensions);
    VkDeviceCreateInfo dci = {};
    dci.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO;
    dci.pNext = &f2;
    dci.queueCreateInfoCount = primeFamily == family ? 1 : 2;
    dci.pQueueCreateInfos = queueInfos;
    dci.enabledExtensionCount = uint32_t(extensionPtrs.size());
    dci.ppEnabledExtensionNames = extensionPtrs.isEmpty() ? nullptr : extensionPtrs.constData();
    VkDevice device = VK_NULL_HANDLE;
    if (g_createFailures.take()) {
        // N3.6, audit 11 M2 (harness only): vkCreateDevice failing, as it may while the driver still resets after a TDR.
        *error = QStringLiteral("vkCreateDevice: ") + vkResultName(VK_ERROR_INITIALIZATION_FAILED)
            + QStringLiteral(" (forced by the harness)");
        return {};
    }
    VkResult created = VK_ERROR_INITIALIZATION_FAILED;
    {
        const UpscaleDriverScope alone;       // never beside NGX's start on another device
        created = createDevice(physDev, &dci, nullptr, &device);
    }
    if (created != VK_SUCCESS) {
        *error = QStringLiteral("vkCreateDevice: ") + vkResultName(created);
        return {};
    }
    if (inst->validationLoaded) {
        // A debug-utils name, so that validation messages say whose object it is.
        auto setName = inst->loader.get<PFN_vkSetDebugUtilsObjectNameEXT>(vk, "vkSetDebugUtilsObjectNameEXT");
        if (setName) {
            const QByteArray text = QByteArrayLiteral("srpss native core VkDevice");
            VkDebugUtilsObjectNameInfoEXT info = {};
            info.sType = VK_STRUCTURE_TYPE_DEBUG_UTILS_OBJECT_NAME_INFO_EXT;
            info.objectType = VK_OBJECT_TYPE_DEVICE;
            info.objectHandle = uint64_t(reinterpret_cast<quintptr>(device));
            info.pObjectName = text.constData();
            setName(device, &info);
        }
    }
    std::unique_ptr<VulkanDevice> out(new VulkanDevice);
    out->m_device = quint64(reinterpret_cast<quintptr>(device));
    {
        // N3.2 (D15 point 3): QRhi never checks these, so the core records them once from the device it made.
        QJsonObject facts;
        facts.insert(QStringLiteral("min_uniform_buffer_offset_alignment"),
                     double(props.limits.minUniformBufferOffsetAlignment));
        facts.insert(QStringLiteral("max_uniform_buffer_range"), double(props.limits.maxUniformBufferRange));
        facts.insert(QStringLiteral("max_descriptor_set_uniform_buffers_dynamic"),
                     double(props.limits.maxDescriptorSetUniformBuffersDynamic));
        facts.insert(QStringLiteral("max_storage_buffer_range"), double(props.limits.maxStorageBufferRange));
        facts.insert(QStringLiteral("multi_draw_indirect"), f2.features.multiDrawIndirect == VK_TRUE);
        facts.insert(QStringLiteral("draw_indirect_first_instance"),
                     f2.features.drawIndirectFirstInstance == VK_TRUE);
        facts.insert(QStringLiteral("shader_draw_parameters"), f11.shaderDrawParameters == VK_TRUE);
        facts.insert(QStringLiteral("device_name"), QString::fromUtf8(props.deviceName));
        // The upscalers (upscalers.h) need the device's physical device and the instance (19 Dec).
        facts.insert(QStringLiteral("physical_device_handle"),
                     QString::number(quint64(reinterpret_cast<quintptr>(physDev))));
        facts.insert(QStringLiteral("queue_family"), double(family));
        facts.insert(QStringLiteral("queue_count"), double(queueCount)); // 1: the job queue (N3.8), then the prime threads'
        facts.insert(QStringLiteral("prime_queue_family"), double(primeFamily));
        facts.insert(QStringLiteral("prime_queues"), double(primeQueues));
        facts.insert(QStringLiteral("enabled_device_extensions"), QJsonArray::fromStringList(
                         [&extensions] { QStringList names; for (const QByteArray &e : extensions) names.append(QString::fromLatin1(e)); return names; }()));
        facts.insert(QStringLiteral("driver_version"), double(props.driverVersion));
        facts.insert(QStringLiteral("vendor_id"), double(props.vendorID));
        facts.insert(QStringLiteral("device_id"), double(props.deviceID));
        facts.insert(QStringLiteral("api_version"), double(props.apiVersion));
        facts.insert(QStringLiteral("pipeline_cache_uuid"),
                     QString::fromLatin1(QByteArray(reinterpret_cast<const char *>(props.pipelineCacheUUID),
                                                    VK_UUID_SIZE).toHex()));
        // N3.3 (D16 point 6): compute needs the graphics family's compute bit (QRhi::Compute), and a storage image its
        // format's STORAGE_IMAGE feature (R16F needs the extended storage formats); read once here, never assumed.
        facts.insert(QStringLiteral("queue_family_compute"), (families[family].queueFlags & VK_QUEUE_COMPUTE_BIT) != 0);
        facts.insert(QStringLiteral("shader_storage_image_extended_formats"),
                     f2.features.shaderStorageImageExtendedFormats == VK_TRUE);
        facts.insert(QStringLiteral("max_compute_work_group_count_x"), double(props.limits.maxComputeWorkGroupCount[0]));
        facts.insert(QStringLiteral("max_compute_work_group_invocations"),
                     double(props.limits.maxComputeWorkGroupInvocations));
        auto getFormat = inst->loader.get<PFN_vkGetPhysicalDeviceFormatProperties>(vk,
                                                                                  "vkGetPhysicalDeviceFormatProperties");
        if (getFormat) {
            const struct { const char *name; VkFormat format; } storageFormats[] = {
                { "rgba8", VK_FORMAT_R8G8B8A8_UNORM }, { "rgba16f", VK_FORMAT_R16G16B16A16_SFLOAT },
                { "rgba32f", VK_FORMAT_R32G32B32A32_SFLOAT }, { "r16f", VK_FORMAT_R16_SFLOAT },
                { "r32f", VK_FORMAT_R32_SFLOAT } };
            QJsonObject storage;
            for (const auto &f : storageFormats) {
                VkFormatProperties fp = {};
                getFormat(physDev, f.format, &fp);
                storage.insert(QLatin1String(f.name), (fp.optimalTilingFeatures & VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT) != 0);
            }
            facts.insert(QStringLiteral("storage_image_formats"), storage);
            // N3.4 (D17 point 3): which target formats blend as colour attachments (QRhi never asks).
            QJsonObject blend;
            for (const auto &f : storageFormats) {
                VkFormatProperties fp = {};
                getFormat(physDev, f.format, &fp);
                blend.insert(QLatin1String(f.name),
                             (fp.optimalTilingFeatures & VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT) != 0);
            }
            facts.insert(QStringLiteral("color_attachment_blend"), blend);
            // ABI 33 (N5.4): which storage-image formats a linear sampler filters (Vulkan guarantees no linear
            // filtering of 32-bit float formats; Waveform's world field and floor give are RGBA32F read linearly).
            QJsonObject linear;
            for (const auto &f : storageFormats) {
                VkFormatProperties fp = {};
                getFormat(physDev, f.format, &fp);
                linear.insert(QLatin1String(f.name),
                              (fp.optimalTilingFeatures & VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT) != 0);
            }
            facts.insert(QStringLiteral("linear_filter_formats"), linear);
            // ABI 83 (N4.h): whether a D32F is drawn into and filtered (a comparing sampler's 2x2 taps); Vulkan promises
            // no filtering of it, and QRhi asks about neither.
            VkFormatProperties depth32 = {};
            getFormat(physDev, VK_FORMAT_D32_SFLOAT, &depth32);
            constexpr VkFormatFeatureFlags shadow = VK_FORMAT_FEATURE_DEPTH_STENCIL_ATTACHMENT_BIT
                | VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT | VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT;
            facts.insert(QStringLiteral("d32f_linear_filter"), (depth32.optimalTilingFeatures & shadow) == shadow);
        }
        // N3.4 (D17 point 3): the per-attachment blend and per-sample shading features as enabled on this device.
        facts.insert(QStringLiteral("independent_blend"), f2.features.independentBlend == VK_TRUE);
        facts.insert(QStringLiteral("sample_rate_shading"), f2.features.sampleRateShading == VK_TRUE);
        // D6 / N6.7 readiness (ABI 50): supported and enabled apart. Enabled is what this device was created with, and
        // the extension's command resolving on the created device (vkGetDeviceProcAddr answers null for a command of an
        // extension the device was not created with) shows it, never the advertised extension alone.
        QJsonObject meshFacts;
        meshFacts.insert(QStringLiteral("extension_advertised"), meshAdvertised);
        meshFacts.insert(QStringLiteral("artificially_absent"), meshAbsentForced);
        meshFacts.insert(QStringLiteral("extension_supported"), meshOffered);
        meshFacts.insert(QStringLiteral("device_api_1_2"), deviceApi12);
        meshFacts.insert(QStringLiteral("mesh_shader_supported"), meshProbed && meshQueried.meshShader == VK_TRUE);
        meshFacts.insert(QStringLiteral("task_shader_supported"), meshProbed && meshQueried.taskShader == VK_TRUE);
        meshFacts.insert(QStringLiteral("multiview_mesh_shader_supported"),
                         meshProbed && meshQueried.multiviewMeshShader == VK_TRUE);
        meshFacts.insert(QStringLiteral("primitive_fragment_shading_rate_mesh_shader_supported"),
                         meshProbed && meshQueried.primitiveFragmentShadingRateMeshShader == VK_TRUE);
        meshFacts.insert(QStringLiteral("mesh_shader_queries_supported"),
                         meshProbed && meshQueried.meshShaderQueries == VK_TRUE);
        meshFacts.insert(QStringLiteral("extension_enabled"), meshEnable);
        meshFacts.insert(QStringLiteral("mesh_shader_enabled"), meshEnable && mesh.meshShader == VK_TRUE);
        meshFacts.insert(QStringLiteral("task_shader_enabled"), meshEnable && mesh.taskShader == VK_TRUE);
        auto getDeviceProcAddr = inst->loader.get<PFN_vkGetDeviceProcAddr>(vk, "vkGetDeviceProcAddr");
        const bool drawResolves = getDeviceProcAddr && getDeviceProcAddr(device, "vkCmdDrawMeshTasksEXT") != nullptr;
        meshFacts.insert(QStringLiteral("draw_command_resolves"), drawResolves);
        const bool meshAvailable = meshEnable && drawResolves;
        if (meshEnable && !drawResolves)
            meshWhy = QStringLiteral("the device was created with VK_EXT_mesh_shader but vkCmdDrawMeshTasksEXT does not "
                                     "resolve on it");
        meshFacts.insert(QStringLiteral("available"), meshAvailable);
        meshFacts.insert(QStringLiteral("why_unavailable"), meshAvailable ? QString() : meshWhy);
        if (meshPropsRead) {
            const auto triple = [](const uint32_t v[3]) {
                return QJsonArray { double(v[0]), double(v[1]), double(v[2]) };
            };
            QJsonObject limits;
            limits.insert(QStringLiteral("max_mesh_output_vertices"), double(meshProps.maxMeshOutputVertices));
            limits.insert(QStringLiteral("max_mesh_output_primitives"), double(meshProps.maxMeshOutputPrimitives));
            limits.insert(QStringLiteral("max_mesh_output_components"), double(meshProps.maxMeshOutputComponents));
            limits.insert(QStringLiteral("max_mesh_output_layers"), double(meshProps.maxMeshOutputLayers));
            limits.insert(QStringLiteral("max_mesh_output_memory_size"), double(meshProps.maxMeshOutputMemorySize));
            limits.insert(QStringLiteral("max_mesh_shared_memory_size"), double(meshProps.maxMeshSharedMemorySize));
            limits.insert(QStringLiteral("max_mesh_work_group_invocations"),
                          double(meshProps.maxMeshWorkGroupInvocations));
            limits.insert(QStringLiteral("max_mesh_work_group_size"), triple(meshProps.maxMeshWorkGroupSize));
            limits.insert(QStringLiteral("max_mesh_work_group_count"), triple(meshProps.maxMeshWorkGroupCount));
            limits.insert(QStringLiteral("max_mesh_work_group_total_count"),
                          double(meshProps.maxMeshWorkGroupTotalCount));
            limits.insert(QStringLiteral("max_preferred_mesh_work_group_invocations"),
                          double(meshProps.maxPreferredMeshWorkGroupInvocations));
            limits.insert(QStringLiteral("max_task_work_group_invocations"),
                          double(meshProps.maxTaskWorkGroupInvocations));
            limits.insert(QStringLiteral("max_task_work_group_size"), triple(meshProps.maxTaskWorkGroupSize));
            limits.insert(QStringLiteral("max_task_work_group_count"), triple(meshProps.maxTaskWorkGroupCount));
            limits.insert(QStringLiteral("max_task_work_group_total_count"),
                          double(meshProps.maxTaskWorkGroupTotalCount));
            limits.insert(QStringLiteral("max_task_payload_size"), double(meshProps.maxTaskPayloadSize));
            limits.insert(QStringLiteral("max_preferred_task_work_group_invocations"),
                          double(meshProps.maxPreferredTaskWorkGroupInvocations));
            limits.insert(QStringLiteral("prefers_local_invocation_vertex_output"),
                          meshProps.prefersLocalInvocationVertexOutput == VK_TRUE);
            limits.insert(QStringLiteral("prefers_local_invocation_primitive_output"),
                          meshProps.prefersLocalInvocationPrimitiveOutput == VK_TRUE);
            meshFacts.insert(QStringLiteral("limits"), limits);
        }
        facts.insert(QStringLiteral("mesh_shader"), meshFacts);
        // ABI 92: the SPIR-V capabilities a shader may ask of this device, by their numbers, from the features enabled
        // above (Vulkan's own table of them). One that stands here for no device is refused before the driver is asked
        // (pipeline_recipe.h recipeFits): a shipped shader that asks for a new one gets its line here.
        const VkPhysicalDeviceFeatures &has = f2.features;
        const struct { int capability; VkBool32 given; } spirv[] = {
            { 0, true }, { 1, true },                                   // Matrix, Shader
            { 2, has.geometryShader }, { 3, has.tessellationShader },
            { 9, f12.shaderFloat16 }, { 10, has.shaderFloat64 }, { 11, has.shaderInt64 }, { 22, has.shaderInt16 },
            { 39, f12.shaderInt8 },
            { 25, has.shaderImageGatherExtended }, { 27, has.shaderStorageImageMultisample },
            { 28, has.shaderUniformBufferArrayDynamicIndexing }, { 29, has.shaderSampledImageArrayDynamicIndexing },
            { 30, has.shaderStorageBufferArrayDynamicIndexing }, { 31, has.shaderStorageImageArrayDynamicIndexing },
            { 32, has.shaderClipDistance }, { 33, has.shaderCullDistance },
            { 34, has.imageCubeArray }, { 45, has.imageCubeArray },     // ImageCubeArray, SampledCubeArray
            { 35, has.sampleRateShading }, { 52, has.sampleRateShading }, // SampleRateShading, InterpolationFunction
            { 40, true }, { 42, has.shaderResourceMinLod },             // InputAttachment, MinLod
            { 43, true }, { 44, true }, { 46, true }, { 47, true },     // 1D images and texel buffers
            { 48, has.shaderStorageImageMultisample },                  // ImageMSArray
            { 49, has.shaderStorageImageExtendedFormats }, { 50, true }, { 51, true }, // ImageQuery, DerivativeControl
            { 55, has.shaderStorageImageReadWithoutFormat }, { 56, has.shaderStorageImageWriteWithoutFormat },
            { 57, has.multiViewport },
            { 4422, fsr.pipelineFragmentShadingRate || fsr.primitiveFragmentShadingRate },
            { 4427, f11.shaderDrawParameters }, { 4439, f11.multiview },
            { 5283, meshAvailable }, { 5345, f12.vulkanMemoryModel } };
        QJsonArray capabilities;
        for (const auto &c : spirv) {
            if (c.given)
                capabilities.append(double(c.capability));
        }
        facts.insert(QStringLiteral("spirv_capabilities"), capabilities);
        QMutexLocker lock(&g_factsMutex);
        g_deviceFacts.insert(out->m_device, facts);
    }
    out->m_physicalDevice = quint64(reinterpret_cast<quintptr>(physDev));
    out->m_family = family;
    out->m_queues = queueCount;
    out->m_deviceFault = extensions.contains(QByteArrayLiteral("VK_EXT_device_fault")) && fault.deviceFault == VK_TRUE;
    out->m_name = QString::fromUtf8(props.deviceName);
    if (queueCount >= 2 || primeQueues) {
        // The job service (N3.8): an object now; its thread and its QRhi at the first job.
        JobDevice jobDevice;
        jobDevice.instance = inst->adopted.get();
        jobDevice.physicalDevice = out->m_physicalDevice;
        jobDevice.device = out->m_device;
        jobDevice.family = family;
        jobDevice.uploads = queueCount >= 2;
        jobDevice.queueIndex = 1;
        jobDevice.primeQueues = int(primeQueues);
        jobDevice.primeFamily = primeFamily;
        jobDevice.firstPrimeQueue = firstPrimeQueue;
        jobDevice.debugMarkers = inst->validationLoaded;
        // N3.6 (pipeline_cache.h): the core's file beside Qt Quick's, checked against this device as Qt checks its own.
        jobDevice.cacheIdentity.backend = QStringLiteral("vulkan");
        jobDevice.cacheIdentity.driverVersion = props.driverVersion;
        jobDevice.cacheIdentity.vendorId = props.vendorID;
        jobDevice.cacheIdentity.deviceId = props.deviceID;
        jobDevice.cacheIdentity.cacheUuid = QByteArray(reinterpret_cast<const char *>(props.pipelineCacheUUID),
                                                       VK_UUID_SIZE);
        jobDevice.cacheFile = pipelineCacheFile(pipelineCacheDirectory(), jobDevice.cacheIdentity.backend);
        out->m_jobs = JobService::create(createRhiUploadBackend(jobDevice), out->m_device,
                                         QStringLiteral("device %1").arg(out->m_device));
    }
    // ABI 75 (upscalers.h): the device known to the upscalers, NGX starting on it when it is in use or wanted, once the
    // windows of this start have their devices.
    upscaleDeviceKnown(quint64(reinterpret_cast<quintptr>(vk)), out->m_physicalDevice, out->m_device,
                    reinterpret_cast<void *>(inst->loader.getInstanceProcAddr),
                    reinterpret_cast<void *>(inst->loader.get<PFN_vkGetDeviceProcAddr>(vk, "vkGetDeviceProcAddr")),
                    props.vendorID, upscalersLack);
    ++inst->liveDevices;
    return out;
}

VulkanDevice::~VulkanDevice()
{
    destroy();
}

QJsonObject VulkanDevice::applyTo(QQuickWindow *window) const
{
    if (!window || !g_instance || !g_instance->adopted || !m_device)
        return {};
    QQuickGraphicsConfiguration config = window->graphicsConfiguration();
    if (g_instance->validationLoaded) {
        // With validation, Qt's QRhi names its resources and labels its passes (QRhi::EnableDebugMarkers), so a
        // message names Qt's objects as well as ours. Read by createRhi for an imported device too (facts E2).
        config.setDebugMarkers(true);
    }
    // N3.6 defect (22 Nov): Qt Quick's own pipeline cache file, named for this window, because Qt skips its automatic file
    // for an SRPSS window's flags (pipeline_cache.h). Read by createRhi and destroyRhi for an imported device too.
    const QJsonObject pipelineCache = useQtQuickPipelineCacheFile(&config, pipelineCacheDirectory(),
                                                                  QStringLiteral("vulkan"));
    window->setGraphicsConfiguration(config);
    window->setVulkanInstance(g_instance->adopted.get());
    window->setGraphicsDevice(QQuickGraphicsDevice::fromDeviceObjects(
        reinterpret_cast<VkPhysicalDevice>(quintptr(m_physicalDevice)), reinterpret_cast<VkDevice>(quintptr(m_device)),
        int(m_family), 0));
    return pipelineCache;
}

void VulkanDevice::giveDeviceTo(QQuickWindow *window) const
{
    if (!window || !m_device)
        return;
    window->setGraphicsDevice(QQuickGraphicsDevice::fromDeviceObjects(
        reinterpret_cast<VkPhysicalDevice>(quintptr(m_physicalDevice)), reinterpret_cast<VkDevice>(quintptr(m_device)),
        int(m_family), 0));
}

QJsonObject VulkanDevice::faultReport() const
{
    QJsonObject o;
    o.insert(QStringLiteral("vk_device"), QString::number(m_device));
    if (!m_device || !g_instance) {
        o.insert(QStringLiteral("queried"), false);
        o.insert(QStringLiteral("why"), QStringLiteral("no device"));
        return o;
    }
    if (!m_deviceFault) {
        o.insert(QStringLiteral("queried"), false);
        o.insert(QStringLiteral("why"), QStringLiteral("VK_EXT_device_fault (or its deviceFault feature) is not "
                                                       "enabled on this device"));
        return o;
    }
    const VkDevice device = reinterpret_cast<VkDevice>(quintptr(m_device));
    auto getDeviceProcAddr = g_instance->loader.get<PFN_vkGetDeviceProcAddr>(g_instance->instance,
                                                                            "vkGetDeviceProcAddr");
    auto getFault = getDeviceProcAddr ? reinterpret_cast<PFN_vkGetDeviceFaultInfoEXT>(
                                            getDeviceProcAddr(device, "vkGetDeviceFaultInfoEXT"))
                                      : nullptr;
    if (!getFault) {
        o.insert(QStringLiteral("queried"), false);
        o.insert(QStringLiteral("why"), QStringLiteral("vkGetDeviceFaultInfoEXT did not resolve"));
        return o;
    }
    VkDeviceFaultCountsEXT counts = {};
    counts.sType = VK_STRUCTURE_TYPE_DEVICE_FAULT_COUNTS_EXT;
    VkResult result = getFault(device, &counts, nullptr);
    o.insert(QStringLiteral("queried"), true);
    o.insert(QStringLiteral("counts_result"), int(result));
    if (result != VK_SUCCESS && result != VK_INCOMPLETE)
        return o;
    QList<VkDeviceFaultAddressInfoEXT> addresses;
    addresses.resize(qsizetype(counts.addressInfoCount));
    QList<VkDeviceFaultVendorInfoEXT> vendors;
    vendors.resize(qsizetype(counts.vendorInfoCount));
    counts.vendorBinarySize = 0; // the vendor's binary crash dump is not read (its format is the vendor's own)
    VkDeviceFaultInfoEXT info = {};
    info.sType = VK_STRUCTURE_TYPE_DEVICE_FAULT_INFO_EXT;
    info.pAddressInfos = addresses.isEmpty() ? nullptr : addresses.data();
    info.pVendorInfos = vendors.isEmpty() ? nullptr : vendors.data();
    info.pVendorBinaryData = nullptr;
    result = getFault(device, &counts, &info);
    o.insert(QStringLiteral("info_result"), int(result));
    if (result != VK_SUCCESS && result != VK_INCOMPLETE)
        return o;
    o.insert(QStringLiteral("description"), QString::fromUtf8(info.description));
    QJsonArray addressList;
    for (uint32_t i = 0; i < counts.addressInfoCount && i < uint32_t(addresses.size()); ++i) {
        QJsonObject a;
        a.insert(QStringLiteral("type"), int(addresses[qsizetype(i)].addressType));
        a.insert(QStringLiteral("address"),
                 QStringLiteral("0x%1").arg(qulonglong(addresses[qsizetype(i)].reportedAddress), 0, 16));
        a.insert(QStringLiteral("precision"), double(addresses[qsizetype(i)].addressPrecision));
        addressList.append(a);
    }
    o.insert(QStringLiteral("addresses"), addressList);
    QJsonArray vendorList;
    for (uint32_t i = 0; i < counts.vendorInfoCount && i < uint32_t(vendors.size()); ++i) {
        QJsonObject v;
        v.insert(QStringLiteral("description"), QString::fromUtf8(vendors[qsizetype(i)].description));
        v.insert(QStringLiteral("code"), QStringLiteral("0x%1").arg(qulonglong(vendors[qsizetype(i)].vendorFaultCode),
                                                                  0, 16));
        v.insert(QStringLiteral("data"), QStringLiteral("0x%1").arg(qulonglong(vendors[qsizetype(i)].vendorFaultData),
                                                                  0, 16));
        vendorList.append(v);
    }
    o.insert(QStringLiteral("vendor_faults"), vendorList);
    return o;
}

QJsonObject vulkanDeviceFacts(quint64 device)
{
    QMutexLocker lock(&g_factsMutex);
    return g_deviceFacts.value(device);
}

void setDeviceWithoutIndependentBlend(bool without)
{
    g_withoutIndependentBlend.storeRelease(without ? 1 : 0);
}

bool deviceWithoutIndependentBlend()
{
    return g_withoutIndependentBlend.loadAcquire() != 0;
}

void setDeviceWithoutUpscalerExtensions(bool without)
{
    g_withoutUpscalerExtensions.storeRelease(without ? 1 : 0);
}

void setDeviceWithoutMeshShader(bool without)
{
    g_withoutMeshShader.storeRelease(without ? 1 : 0);
}

bool deviceWithoutMeshShader()
{
    return g_withoutMeshShader.loadAcquire() != 0;
}

void setDeviceWithOneGraphicsQueue(bool one)
{
    g_oneGraphicsQueue.storeRelease(one ? 1 : 0);
}

namespace {

// ------------------------------------------------------------------ N3.6, checkpoint audit 11 (harness only)

// QVulkanDeviceFunctions keeps its table in its one private member (d_ptr). An explicit instantiation may name a
// private member ([temp.spec.general]/6): the standard's way to reach it, with no guess at the class's layout.
struct DeviceFunctionsTable
{
    using type = QScopedPointer<QVulkanDeviceFunctionsPrivate> QVulkanDeviceFunctions::*;
    friend type deviceFunctionsTable(DeviceFunctionsTable);
};
template <typename Tag, typename Tag::type Member>
struct PrivateMember
{
    friend typename Tag::type deviceFunctionsTable(Tag) { return Member; }
};
template struct PrivateMember<DeviceFunctionsTable, &QVulkanDeviceFunctions::d_ptr>;

// M1: the armed loss. Written under g_lossMutex before the table's entry is exchanged (a full barrier), read by the
// replacement entry on any thread that submits through the device's table (Qt's render thread, the job thread).
QMutex &g_lossMutex = *new QMutex;
quint64 g_lossDevice = 0;                    // under g_lossMutex
PFN_vkVoidFunction *g_lossSlot = nullptr;    // the table's vkQueueSubmit entry (under g_lossMutex)
PFN_vkQueueSubmit g_lossOriginal = nullptr;  // the driver's (the entry's value before it was exchanged)
PFN_vkQueueWaitIdle g_lossWaitIdle = nullptr; // the driver's, for the queue the loss answers
QAtomicInteger<quintptr> g_lossQueue { 0 };   // Qt's queue (VkQueue)
QAtomicInt g_lossArmed { 0 };                // 0 off, 1 the next submit, 2 every submit (sticky)
QAtomicInt g_lossSticky { 0 };
QAtomicInteger<qint64> g_lossInjected { 0 };
QAtomicInteger<qint64> g_lossForwarded { 0 };

VKAPI_ATTR VkResult VKAPI_CALL lossQueueSubmit(VkQueue queue, uint32_t submitCount, const VkSubmitInfo *submits,
                                               VkFence fence)
{
    if (reinterpret_cast<quintptr>(queue) == g_lossQueue.loadAcquire()) {
        const int armed = g_lossArmed.loadAcquire();
        if (armed == 2 || (armed == 1 && g_lossArmed.testAndSetOrdered(1, 0))) {
            g_lossInjected.fetchAndAddRelaxed(1);
            // A lost device has no work left; this one is alive, and QRhi skips its waits after a loss, so the queue's
            // earlier frames are let finish here (the submitting thread holds the queue) before Qt tears them down.
            if (g_lossWaitIdle)
                g_lossWaitIdle(queue);
            return VK_ERROR_DEVICE_LOST; // nothing submitted, as the driver does for a lost device
        }
    }
    g_lossForwarded.fetchAndAddRelaxed(1);
    return g_lossOriginal(queue, submitCount, submits, fence);
}

// Under g_lossMutex: the table's entry back to the driver's (the device is going, or another is armed).
void restoreLossSlotLocked()
{
    if (g_lossSlot && g_lossOriginal) {
#ifdef Q_OS_LINUX
        __atomic_exchange_n(g_lossSlot, reinterpret_cast<PFN_vkVoidFunction>(g_lossOriginal), __ATOMIC_SEQ_CST);
#else
        InterlockedExchangePointer(reinterpret_cast<PVOID volatile *>(g_lossSlot),
                                   reinterpret_cast<PVOID>(g_lossOriginal));
#endif
    }
    g_lossArmed.storeRelease(0);
    g_lossQueue.storeRelease(0);
    g_lossSlot = nullptr;
    g_lossDevice = 0;
}

// Under g_lossMutex, from the device's destruction (before resetDeviceFunctions frees the table).
void disarmSubmitLoss(quint64 device)
{
    QMutexLocker lock(&g_lossMutex);
    if (g_lossDevice == device)
        restoreLossSlotLocked();
}

} // namespace

bool injectSubmitLoss(quint64 device, quint32 family, bool sticky, QString *error)
{
    if (!g_instance || !g_instance->adopted || !device) {
        *error = QStringLiteral("no Vulkan device of the module's");
        return false;
    }
    QMutexLocker lock(&g_lossMutex);
    if (g_lossDevice && g_lossDevice != device) {
        *error = QStringLiteral("another device's loss is armed");
        return false;
    }
    const VkDevice dev = reinterpret_cast<VkDevice>(quintptr(device));
    QVulkanDeviceFunctions *df = g_instance->adopted->deviceFunctions(dev); // the one Qt's QRhi holds (cached per device)
    QVulkanFunctions *f = g_instance->adopted->functions();
    if (!df || !f) {
        *error = QStringLiteral("the instance has no function table for the device");
        return false;
    }
    if (!g_lossSlot) {
        // The entry QVulkanDeviceFunctionsPrivate resolved for vkQueueSubmit (it resolves every entry through the
        // instance's vkGetDeviceProcAddr), found by value: exactly one entry must hold it.
        const PFN_vkVoidFunction real = f->vkGetDeviceProcAddr(dev, "vkQueueSubmit");
        QVulkanDeviceFunctionsPrivate *table = (df->*deviceFunctionsTable(DeviceFunctionsTable())).data();
        if (!real || !table) {
            *error = QStringLiteral("vkQueueSubmit did not resolve");
            return false;
        }
        const int entries = int(sizeof(table->m_funcs) / sizeof(table->m_funcs[0]));
        PFN_vkVoidFunction *slot = nullptr;
        int matches = 0;
        for (int i = 0; i < entries; ++i) {
            if (table->m_funcs[i] == real) {
                slot = &table->m_funcs[i];
                ++matches;
            }
        }
        if (matches != 1) {
            *error = QStringLiteral("vkQueueSubmit is %1 of the table's %2 entries, not one").arg(matches).arg(entries);
            return false;
        }
        VkQueue queue = VK_NULL_HANDLE;
        df->vkGetDeviceQueue(dev, family, 0, &queue);
#ifdef Q_OS_LINUX
        auto waitIdle = reinterpret_cast<PFN_vkQueueWaitIdle>(f->vkGetDeviceProcAddr(dev, "vkQueueWaitIdle"));
        if (reinterpret_cast<quintptr>(slot) % alignof(PFN_vkVoidFunction) || !queue || !waitIdle) {
            *error = QStringLiteral("Linux loss injection needs an aligned table slot, actual queue and vkQueueWaitIdle");
            return false;
        }
#endif
        g_lossOriginal = reinterpret_cast<PFN_vkQueueSubmit>(real);
#ifdef Q_OS_LINUX
        g_lossWaitIdle = waitIdle;
#else
        g_lossWaitIdle = reinterpret_cast<PFN_vkQueueWaitIdle>(f->vkGetDeviceProcAddr(dev, "vkQueueWaitIdle"));
#endif
        g_lossQueue.storeRelease(reinterpret_cast<quintptr>(queue));
        g_lossSlot = slot;
        g_lossDevice = device;
#ifdef Q_OS_LINUX
        __atomic_exchange_n(slot, reinterpret_cast<PFN_vkVoidFunction>(&lossQueueSubmit), __ATOMIC_SEQ_CST);
#else
        InterlockedExchangePointer(reinterpret_cast<PVOID volatile *>(slot), reinterpret_cast<PVOID>(&lossQueueSubmit));
#endif
    }
    g_lossSticky.storeRelease(sticky ? 1 : 0);
    g_lossArmed.storeRelease(sticky ? 2 : 1);
    return true;
}

QJsonObject submitLossJson()
{
    QJsonObject o;
    {
        QMutexLocker lock(&g_lossMutex);
        o.insert(QStringLiteral("device"), QString::number(g_lossDevice));
        o.insert(QStringLiteral("table_entry_replaced"), g_lossSlot != nullptr);
    }
    o.insert(QStringLiteral("armed"), g_lossArmed.loadAcquire() != 0);
    o.insert(QStringLiteral("sticky"), g_lossSticky.loadAcquire() != 0);
    o.insert(QStringLiteral("injected"), double(g_lossInjected.loadRelaxed()));
    o.insert(QStringLiteral("forwarded"), double(g_lossForwarded.loadRelaxed()));
    return o;
}

void setDeviceCreateFailures(int count)
{
    g_createFailures.set(count);
}

QJsonObject deviceCreateFailuresJson()
{
    return g_createFailures.toJson();
}

void setExtensionListFailures(int failures, int incomplete)
{
    if (failures >= 0)
        g_listFailures.set(failures);
    if (incomplete >= 0)
        g_listsIncomplete.set(incomplete);
}

QJsonObject extensionListFailuresJson()
{
    QJsonObject o;
    o.insert(QStringLiteral("failures"), g_listFailures.toJson());
    o.insert(QStringLiteral("incomplete"), g_listsIncomplete.toJson());
    return o;
}

bool VulkanDevice::markLost()
{
    if (m_lost)
        return false;
    m_lost = true;
    return true;
}

namespace {

struct RawVulkanEntry
{
    RawVulkanObject object;
    qint64 retiredAtEdge = 0;
};

QMutex &g_rawMutex = *new QMutex;
QList<RawVulkanEntry> &g_raw = *new QList<RawVulkanEntry>; // under g_rawMutex
QAtomicInt g_rawPending { 0 };
QAtomicInteger<qint64> g_rawDeferred { 0 };
QAtomicInteger<qint64> g_rawReleasedAtEdges { 0 };
QAtomicInteger<qint64> g_rawReleasedAtIdle { 0 };

void destroyRaw(const RawVulkanObject &object)
{
    if (!object.functions || !object.device || !object.handle)
        return;
    const VkDevice device = reinterpret_cast<VkDevice>(quintptr(object.device));
    switch (object.kind) {
    case RawVulkanKind::QueryPool:
        object.functions->vkDestroyQueryPool(device, reinterpret_cast<VkQueryPool>(quintptr(object.handle)), nullptr);
        break;
    case RawVulkanKind::ImageView:
        object.functions->vkDestroyImageView(device, reinterpret_cast<VkImageView>(quintptr(object.handle)), nullptr);
        break;
    case RawVulkanKind::NgxFeature:
        dlssReleaseFeature(reinterpret_cast<void *>(quintptr(object.handle)));
        break;
    case RawVulkanKind::FfxContext:
        fsrReleaseContext(reinterpret_cast<void *>(quintptr(object.handle)));
        break;
    case RawVulkanKind::Pipeline:
        object.functions->vkDestroyPipeline(device, reinterpret_cast<VkPipeline>(quintptr(object.handle)), nullptr);
        break;
    case RawVulkanKind::PipelineLayout:
        object.functions->vkDestroyPipelineLayout(device, reinterpret_cast<VkPipelineLayout>(quintptr(object.handle)),
                                                  nullptr);
        break;
    case RawVulkanKind::DescriptorSetLayout:
        object.functions->vkDestroyDescriptorSetLayout(
            device, reinterpret_cast<VkDescriptorSetLayout>(quintptr(object.handle)), nullptr);
        break;
    case RawVulkanKind::DescriptorPool:
        object.functions->vkDestroyDescriptorPool(device, reinterpret_cast<VkDescriptorPool>(quintptr(object.handle)),
                                                  nullptr);
        break;
    case RawVulkanKind::Sampler:
        object.functions->vkDestroySampler(device, reinterpret_cast<VkSampler>(quintptr(object.handle)), nullptr);
        break;
    }
}

// Under g_rawMutex: the device's entries `due` says may go, taken out of the queue.
template <typename Due>
QList<RawVulkanObject> takeRaw(quint64 device, Due due)
{
    QList<RawVulkanObject> taken;
    for (qsizetype i = 0; i < g_raw.size();) {
        if (g_raw.at(i).object.device == device && due(g_raw.at(i))) {
            taken.append(g_raw.at(i).object);
            g_raw.removeAt(i);
        } else {
            ++i;
        }
    }
    g_rawPending.storeRelease(int(g_raw.size()));
    return taken;
}

} // namespace

void deferRawVulkanDestroy(const RawVulkanObject &object, qint64 retiredAtEdge)
{
    if (!object.handle)
        return;
    QMutexLocker lock(&g_rawMutex);
    RawVulkanEntry entry;
    entry.object = object;
    entry.retiredAtEdge = retiredAtEdge;
    g_raw.append(entry);
    g_rawPending.storeRelease(int(g_raw.size()));
    g_rawDeferred.fetchAndAddRelaxed(1);
}

int releaseRawVulkan(quint64 device, qint64 edge, int framesInFlight)
{
    if (!device || g_rawPending.loadAcquire() == 0)
        return 0;
    QList<RawVulkanObject> taken;
    {
        QMutexLocker lock(&g_rawMutex);
        taken = takeRaw(device, [edge, framesInFlight](const RawVulkanEntry &entry) {
            return edge >= entry.retiredAtEdge + qint64(framesInFlight);
        });
    }
    for (const RawVulkanObject &object : taken)
        destroyRaw(object); // their last frames completed: no wait
    g_rawReleasedAtEdges.fetchAndAddRelaxed(taken.size());
    return int(taken.size());
}

int releaseAllRawVulkan(quint64 device)
{
    if (!device || g_rawPending.loadAcquire() == 0)
        return 0;
    QList<RawVulkanObject> taken;
    {
        QMutexLocker lock(&g_rawMutex);
        taken = takeRaw(device, [](const RawVulkanEntry &) { return true; });
    }
    for (const RawVulkanObject &object : taken)
        destroyRaw(object); // the device's queues are idle
    g_rawReleasedAtIdle.fetchAndAddRelaxed(taken.size());
    return int(taken.size());
}

bool rawVulkanPending()
{
    return g_rawPending.loadAcquire() != 0;
}

QJsonObject rawVulkanCountsJson()
{
    QJsonObject o;
    o.insert(QStringLiteral("raw_vulkan_deferred"), double(g_rawDeferred.loadRelaxed()));
    o.insert(QStringLiteral("raw_vulkan_released_at_edges"), double(g_rawReleasedAtEdges.loadRelaxed()));
    o.insert(QStringLiteral("raw_vulkan_released_at_idle"), double(g_rawReleasedAtIdle.loadRelaxed()));
    o.insert(QStringLiteral("raw_vulkan_pending"), g_rawPending.loadAcquire());
    return o;
}

namespace {

// ABI 88, GUI thread: the resting devices (keepWindowDevice), never destroyed with the process (as g_instance).
QList<VulkanDevice *> &g_kept = *new QList<VulkanDevice *>;
int g_keepMost = 0;
qint64 g_keptTotal = 0;
qint64 g_keptTaken = 0;
// How long a window's end waits for its job thread to write the shader file (rest(); normally well under half of it).
constexpr int kRestWaitMs = 1500;
// A device's end or rest longer than this names its steps in the log.
constexpr qint64 kSlowEndMs = 250;

QJsonObject keptJson()
{
    QJsonObject o;
    o.insert(QStringLiteral("most"), g_keepMost);
    o.insert(QStringLiteral("resting"), int(g_kept.size()));
    o.insert(QStringLiteral("kept_total"), double(g_keptTotal));
    o.insert(QStringLiteral("taken_total"), double(g_keptTaken));
    return o;
}

} // namespace

bool VulkanDevice::rest(QStringList *steps)
{
    if (!m_device || m_lost || !g_instance || !g_instance->adopted)
        return false;
    QElapsedTimer timer;
    timer.start();
    disarmSubmitLoss(m_device);               // harness: an armed loss was the window's
    const VkDevice device = reinterpret_cast<VkDevice>(quintptr(m_device));
    QVulkanDeviceFunctions *df = g_instance->adopted->deviceFunctions(device);
    // Qt's queue alone: its last user, the window's QRhi, is gone. The job queue is the job thread's, which may submit now
    // (vkDeviceWaitIdle would have to own it too).
    VkQueue queue = VK_NULL_HANDLE;
    df->vkGetDeviceQueue(device, m_family, 0, &queue);
    const VkResult idle = df->vkQueueWaitIdle(queue);
    *steps << (QStringLiteral("vkQueueWaitIdle: ")
               + (idle == VK_SUCCESS ? QStringLiteral("VK_SUCCESS") : vkResultName(idle)));
    if (idle != VK_SUCCESS) {
        markLost();
        return false;
    }
    const int raw = releaseAllRawVulkan(m_device);
    if (raw)
        *steps << QStringLiteral("raw Vulkan objects destroyed at idle: %1").arg(raw);
    if (m_jobs && !m_jobs->windowGone(kRestWaitMs))
        return false;
    *steps << QStringLiteral("device kept for the next window");
    if (timer.elapsed() >= kSlowEndMs)
        qWarning("[VULKAN_DEVICE] a window's device came to rest in %lld ms", static_cast<long long>(timer.elapsed()));
    return true;
}

VulkanDevice::Kept VulkanDevice::keptState()
{
    if (!m_device || m_lost || !g_instance || !g_instance->adopted)
        return Kept::Lost;
    if (m_jobs && !m_jobs->freeForAWindow())
        return Kept::Busy;
    const VkDevice device = reinterpret_cast<VkDevice>(quintptr(m_device));
    QVulkanDeviceFunctions *df = g_instance->adopted->deviceFunctions(device);
    VkQueue queue = VK_NULL_HANDLE;
    df->vkGetDeviceQueue(device, m_family, 0, &queue);
    VkResult result = df->vkQueueSubmit(queue, 0, nullptr, VK_NULL_HANDLE);
    if (result == VK_SUCCESS)
        result = df->vkQueueWaitIdle(queue);
    if (result == VK_SUCCESS)
        return Kept::Ready;
    markLost();
    qWarning("[VULKAN_DEVICE] the kept device was lost while no window had it (%s): the window gets a new one",
             qPrintable(vkResultName(result)));
    return Kept::Lost;
}

QByteArray keepWindowDevicesJson(int most)
{
    g_keepMost = qMax(0, most);
    while (g_kept.size() > g_keepMost)
        delete g_kept.takeFirst();            // destroy(), as a window's end does without the keeping
    return QJsonDocument(keptJson()).toJson(QJsonDocument::Compact);
}

bool keepWindowDevice(std::unique_ptr<VulkanDevice> *device, QStringList *steps)
{
    if (g_keepMost == 0 || !*device || !(*device)->rest(steps))
        return false;
    g_kept.append(device->release());
    ++g_keptTotal;
    while (g_kept.size() > g_keepMost)
        delete g_kept.takeFirst();
    return true;
}

std::unique_ptr<VulkanDevice> takeKeptDevice(const DeviceAdmission &admission)
{
    if (!admission.valid)
        return {};
    for (qsizetype i = g_kept.size() - 1; i >= 0; --i) {
        VulkanDevice *kept = g_kept.at(i);
        if (admission.kind != DeviceAdmission::Kind::Default
            && (kept->physicalDevice() != admission.physicalDevice || kept->family() != admission.family))
            continue;                         // the surface was admitted on another device or family
        const VulkanDevice::Kept state = kept->keptState();
        if (state == VulkanDevice::Kept::Busy)
            continue;
        g_kept.removeAt(i);
        std::unique_ptr<VulkanDevice> taken(kept);
        if (state == VulkanDevice::Kept::Lost)
            continue;                         // destroyed here, told lost
        taken->countEarlierWindow();
        ++g_keptTaken;
        qInfo("[VULKAN_DEVICE] the window takes the device an earlier window left (windows on it before: %d)",
              taken->earlierWindows());
        return taken;
    }
    return {};
}

QStringList VulkanDevice::destroy()
{
    QStringList steps;
    if (!m_device)
        return steps;
    QElapsedTimer timer;                      // a slow end names its steps in the log
    timer.start();
    qint64 jobsMs = 0;
    qint64 idleMs = 0;
    qint64 objectsMs = 0;
    qint64 deviceMs = 0;
    disarmSubmitLoss(m_device); // audit 11 M1 (harness): the table goes with resetDeviceFunctions below
    if (m_jobs) {
        // Audit 11 L2: a device its window's QRhi found lost; the job thread, parked at rest, never met the loss itself,
        // so its teardown would save the lost device's pipeline cache over the good file. Told before the stop.
        if (m_lost)
            m_jobs->deviceWasLost();
        // D9 point 6 and D1's barrier: the job thread is quiesced first (its job in flight abandoned after its own GPU
        // wait, every output destroyed, its QRhi gone), in the device's destruction, never in the GUI's close.
        const QJsonObject stopped = m_jobs->stop();
        steps << (QStringLiteral("job service stopped: ")
                  + QString::fromUtf8(QJsonDocument(stopped).toJson(QJsonDocument::Compact)));
        m_jobs.reset();
        jobsMs = timer.restart();
    }
    {
        QMutexLocker lock(&g_factsMutex);
        g_deviceFacts.remove(m_device);
    }
    const VkDevice device = reinterpret_cast<VkDevice>(quintptr(m_device));
    if (g_instance) {
        auto waitIdle = g_instance->loader.get<PFN_vkDeviceWaitIdle>(g_instance->instance, "vkDeviceWaitIdle");
        auto destroyDevice = g_instance->loader.get<PFN_vkDestroyDevice>(g_instance->instance, "vkDestroyDevice");
        // Every QRhi on this device is gone; the wait also covers any queue Qt's QRhi never waited on (facts A7).
        const VkResult idle = waitIdle ? waitIdle(device) : VK_ERROR_INITIALIZATION_FAILED;
        steps << (QStringLiteral("vkDeviceWaitIdle: ")
                  + (idle == VK_SUCCESS ? QStringLiteral("VK_SUCCESS") : vkResultName(idle)));
        idleMs = timer.restart();
        // N3.6: raw objects still deferred (their window rendered no later edge) go now, the device idle.
        const int raw = releaseAllRawVulkan(m_device);
        if (raw)
            steps << QStringLiteral("raw Vulkan objects destroyed at idle: %1").arg(raw);
        // ABI 70: NGX held on the device (its features went with the raw objects above) shut down before the device;
        // ABI 79: every method's initialisation and the probe joined (FSR's contexts went with the raw objects).
        if (upscaleDeviceRelease(m_device))
            steps << QStringLiteral("NGX shut down");
        objectsMs = timer.restart();
        if (destroyDevice) {
            const UpscaleDriverScope alone;   // as at its creation; NGX's release on it above is over
            destroyDevice(device, nullptr);
            steps << QStringLiteral("vkDestroyDevice");
        }
        deviceMs = timer.restart();
        if (g_instance->adopted) {
            g_instance->adopted->resetDeviceFunctions(device); // QRhi cached them; it never resets an imported device's
            steps << QStringLiteral("resetDeviceFunctions");
        }
        --g_instance->liveDevices;
    }
    m_device = 0;
    if (jobsMs + idleMs + objectsMs + deviceMs >= kSlowEndMs)
        qWarning("[VULKAN_DEVICE] a device's end took %lld ms: job thread %lld, vkDeviceWaitIdle %lld, objects and NGX "
                 "%lld, vkDestroyDevice %lld", static_cast<long long>(jobsMs + idleMs + objectsMs + deviceMs),
                 static_cast<long long>(jobsMs), static_cast<long long>(idleMs), static_cast<long long>(objectsMs),
                 static_cast<long long>(deviceMs));
    return steps;
}

} // namespace srpss_core
