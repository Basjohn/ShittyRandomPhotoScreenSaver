// The upscalers (19 Dec 2026): see upscalers.h and Docs/Guides/Upscalers_DLSS_FSR.md.
#include "upscalers.h"

#include "frame_work.h"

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

#if defined(SRPSS_HAS_DLSS)
#include "../ngx_bridge/ngx_bridge.h"
#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#else
#include <dlfcn.h>
#endif
#endif

#if defined(SRPSS_HAS_FSR)
#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <ffx_api.h>
#include <ffx_api_loader.h>
#else
// ffx_api.h marks its declarations __declspec(dllexport); the core only calls through ffxFunctions' pointers.
#include <dlfcn.h>
#define __declspec(x)
#include <ffx_api.h>
// AMD's loader header holds ffxFunctions, the one table both platforms fill. Off Windows its loader function is
// empty (its GetProcAddress body is Windows-only) and it names an unknown pragma: both warnings stay inside it.
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunknown-pragmas"
#pragma GCC diagnostic ignored "-Wunused-parameter"
#include <ffx_api_loader.h>
#pragma GCC diagnostic pop
#endif
#include <vk/ffx_api_vk.h>
#include <ffx_upscale.h>
#if !defined(_WIN32)
#undef __declspec
#endif
#endif

namespace srpss_core {

namespace {

#if defined(SRPSS_HAS_DLSS)
QString hexResult(unsigned long long value)
{
    return QStringLiteral("0x%1").arg(value, 8, 16, QLatin1Char('0'));
}

// A path as NGX's wide string, in a fixed buffer: the core imports nothing from msvcp140 (the import check: the
// process's copy is shiboken6's), so no std::wstring here.
struct WidePath
{
    wchar_t text[1024] = {};
    explicit WidePath(const QString &path = QString())
    {
        const QString native = QDir::toNativeSeparators(path).left(1023);
        text[native.toWCharArray(text)] = 0;
    }
};

// Where NGX writes its logs and cache: the user's cache folder, never the repository or the install folder.
QString ngxDataPath()
{
    QString base = QStandardPaths::writableLocation(QStandardPaths::CacheLocation);
    if (base.isEmpty())
        base = QDir::tempPath();
    const QString path = QDir(base).filePath(QStringLiteral("srpss_ngx"));
    QDir().mkpath(path);
    return path;
}

#endif

#if defined(SRPSS_HAS_DLSS) || defined(SRPSS_HAS_FSR)
// The folder the core module itself was loaded from (its bridge and the upscalers' runtimes sit beside it).
QString coreModuleDir()
{
#if defined(_WIN32)
    HMODULE self = nullptr;
    if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                            reinterpret_cast<LPCWSTR>(&coreModuleDir), &self))
        return QString();
    wchar_t path[2048] = {};
    const DWORD length = GetModuleFileNameW(self, path, 2047);
    return length ? QFileInfo(QString::fromWCharArray(path, int(length))).absolutePath() : QString();
#else
    Dl_info info = {};
    return dladdr(reinterpret_cast<void *>(&coreModuleDir), &info) && info.dli_fname
        ? QFileInfo(QString::fromLocal8Bit(info.dli_fname)).absolutePath() : QString();
#endif
}
#endif

#if defined(SRPSS_HAS_FSR)
// FFX's loader beside the module: AMD's signed DLL on Windows, on Linux the library built from AMD's source
// (native/core/ffx_loader), holding the loader and the FSR 3.1 upscaler. The library handle (null when absent; *why
// says so) and its five entry points.
#if defined(_WIN32)
constexpr const char kFfxLoaderName[] = "amd_fidelityfx_loader_vk.dll";
#else
constexpr const char kFfxLoaderName[] = "libamd_fidelityfx_loader_vk.so";
#endif

void *openFfxLoader(const QString &dir, ffxFunctions *functions, QString *why)
{
    *functions = {};
    const QString path = QDir(dir).filePath(QString::fromLatin1(kFfxLoaderName));
#if defined(_WIN32)
    HMODULE library = LoadLibraryW(reinterpret_cast<LPCWSTR>(QDir::toNativeSeparators(path).utf16()));
    if (library)
        ffxLoadFunctions(functions, library);
    else if (why)
        *why = QStringLiteral("%1 is not beside the module").arg(QLatin1String(kFfxLoaderName));
#else
    void *library = dlopen(path.toLocal8Bit().constData(), RTLD_NOW | RTLD_LOCAL);
    if (library) {
        functions->CreateContext = reinterpret_cast<PfnFfxCreateContext>(dlsym(library, "ffxCreateContext"));
        functions->DestroyContext = reinterpret_cast<PfnFfxDestroyContext>(dlsym(library, "ffxDestroyContext"));
        functions->Configure = reinterpret_cast<PfnFfxConfigure>(dlsym(library, "ffxConfigure"));
        functions->Query = reinterpret_cast<PfnFfxQuery>(dlsym(library, "ffxQuery"));
        functions->Dispatch = reinterpret_cast<PfnFfxDispatch>(dlsym(library, "ffxDispatch"));
    } else if (why) {
        const char *error = dlerror();
        *why = QStringLiteral("%1 is not beside the module (%2)")
                   .arg(QLatin1String(kFfxLoaderName), QString::fromLocal8Bit(error ? error : "dlopen failed"));
    }
#endif
    return reinterpret_cast<void *>(library);
}

void closeFfxLoader(void *library)
{
    if (!library)
        return;
#if defined(_WIN32)
    FreeLibrary(static_cast<HMODULE>(library));
#else
    dlclose(library);
#endif
}
#endif

#if defined(SRPSS_HAS_DLSS)

// The NGX bridge (ngx_bridge.h), loaded once from the module's folder and kept for the process; null when absent.
struct Bridge
{
    SrpssNgxInstanceExtensionsFn instanceExtensions = nullptr;
    SrpssNgxDeviceExtensionsFn deviceExtensions = nullptr;
    SrpssNgxFactsFn facts = nullptr;
    SrpssNgxRequirementsFn requirements = nullptr;
    SrpssNgxInitFn init = nullptr;
    SrpssNgxOptimalFn optimal = nullptr;
    SrpssNgxCreateFn create = nullptr;
    SrpssNgxEvaluateFn evaluate = nullptr;
    SrpssNgxReleaseFn release = nullptr;
    SrpssNgxMessagesFn messages = nullptr;
    SrpssNgxShutdownFn shutdown = nullptr;
    QString why;
};

const Bridge &bridge()
{
    static const Bridge loaded = [] {
        Bridge b;
        const QDir dir(coreModuleDir());
#if defined(_WIN32)
        const QString path = QDir::toNativeSeparators(dir.filePath(QStringLiteral("srpss_ngx.dll")));
        HMODULE library = LoadLibraryExW(reinterpret_cast<LPCWSTR>(path.utf16()), nullptr,
                                         LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
        const auto symbol = [library](const char *name) {
            return reinterpret_cast<void *>(GetProcAddress(library, name));
        };
#else
        const QString path = dir.filePath(QStringLiteral("libsrpss_ngx.so"));
        void *library = dlopen(path.toLocal8Bit().constData(), RTLD_NOW | RTLD_LOCAL);
        const auto symbol = [library](const char *name) { return dlsym(library, name); };
#endif
        if (!library) {
            b.why = QStringLiteral("the NGX bridge is not beside the module (%1)").arg(path);
            return b;
        }
        const auto version = reinterpret_cast<SrpssNgxBridgeVersionFn>(symbol("srpss_ngx_bridge_version"));
        if (!version || version() != SRPSS_NGX_BRIDGE_VERSION) {
            b.why = QStringLiteral("the NGX bridge beside the module is another version");
            return b;
        }
        b.instanceExtensions = reinterpret_cast<SrpssNgxInstanceExtensionsFn>(symbol("srpss_ngx_instance_extensions"));
        b.deviceExtensions = reinterpret_cast<SrpssNgxDeviceExtensionsFn>(symbol("srpss_ngx_device_extensions"));
        b.facts = reinterpret_cast<SrpssNgxFactsFn>(symbol("srpss_ngx_facts"));
        b.requirements = reinterpret_cast<SrpssNgxRequirementsFn>(symbol("srpss_ngx_requirements"));
        b.init = reinterpret_cast<SrpssNgxInitFn>(symbol("srpss_ngx_init"));
        b.optimal = reinterpret_cast<SrpssNgxOptimalFn>(symbol("srpss_ngx_optimal"));
        b.create = reinterpret_cast<SrpssNgxCreateFn>(symbol("srpss_ngx_create"));
        b.evaluate = reinterpret_cast<SrpssNgxEvaluateFn>(symbol("srpss_ngx_evaluate"));
        b.release = reinterpret_cast<SrpssNgxReleaseFn>(symbol("srpss_ngx_release"));
        b.messages = reinterpret_cast<SrpssNgxMessagesFn>(symbol("srpss_ngx_messages"));
        b.shutdown = reinterpret_cast<SrpssNgxShutdownFn>(symbol("srpss_ngx_shutdown"));
        if (!b.instanceExtensions || !b.deviceExtensions || !b.facts || !b.requirements || !b.init || !b.optimal
            || !b.create
            || !b.evaluate || !b.release || !b.messages || !b.shutdown) {
            b = Bridge {};
            b.why = QStringLiteral("the NGX bridge lacks an entry point");
        }
        return b;
    }();
    return loaded;
}

QByteArrayList names(const SrpssNgxNames &list)
{
    QByteArrayList out;
    for (int i = 0; i < list.count && i < SRPSS_NGX_MAX_NAMES; ++i)
        out.append(QByteArray(list.names[i]));
    return out;
}

QJsonObject dlssFacts(void *instance, void *physical, void *device, void *gipa, void *gdpa)
{
    QJsonObject facts { { QStringLiteral("built_in"), true }, { QStringLiteral("sdk"), QStringLiteral("310.9.16") } };
    const Bridge &b = bridge();
    if (!b.facts) {
        facts.insert(QStringLiteral("available"), false);
        facts.insert(QStringLiteral("why"), b.why);
        return facts;
    }
    const WidePath dataPath { ngxDataPath() };
    const WidePath moduleDir { coreModuleDir() };
    SrpssNgxFacts out = {};
    {
        UpscaleCallScope calls(UpscaleMethod::Dlss, false);
        b.facts(instance, physical, device, gipa, gdpa, moduleDir.text, dataPath.text, &out);
    }
    facts.insert(QStringLiteral("requirements_result"), hexResult(out.requirements_result));
    facts.insert(QStringLiteral("feature_supported_bits"), double(out.feature_supported_bits));
    facts.insert(QStringLiteral("init_result"), hexResult(out.init_result));
    facts.insert(QStringLiteral("capability_result"), hexResult(out.capability_result));
    facts.insert(QStringLiteral("available"), out.available != 0);
    facts.insert(QStringLiteral("needs_updated_driver"), out.needs_updated_driver != 0);
    facts.insert(QStringLiteral("min_driver"), QStringLiteral("%1.%2").arg(out.min_driver_major).arg(out.min_driver_minor));
    facts.insert(QStringLiteral("feature_init_result"), hexResult(out.feature_init_result));
    if (!out.available)
        facts.insert(QStringLiteral("why"), out.init_result != 1 ? QStringLiteral("NGX did not initialise on this device")
                                            : out.needs_updated_driver ? QStringLiteral("the driver is older than DLSS needs")
                                            : QStringLiteral("NGX reports Super Resolution unavailable"));
    return facts;
}
#endif

#if defined(SRPSS_HAS_FSR)
QJsonObject fsrFacts(VkPhysicalDevice physical, VkDevice device, PFN_vkGetDeviceProcAddr gdpa, const QString &moduleDir)
{
    QJsonObject facts { { QStringLiteral("built_in"), true }, { QStringLiteral("sdk"), QStringLiteral("2.4.0") } };
    ffxFunctions functions = {};
    QString why;
    void *loader = openFfxLoader(moduleDir, &functions, &why);
    if (!loader) {
        facts.insert(QStringLiteral("available"), false);
        facts.insert(QStringLiteral("why"), why);
        return facts;
    }
    VkDeviceContext context = { device, physical, gdpa };
    ffxQueryDescGetVersions query = {};
    query.header.type = FFX_API_QUERY_DESC_TYPE_GET_VERSIONS;
    query.createDescType = FFX_API_CREATE_CONTEXT_DESC_TYPE_UPSCALE;
    query.device = &context;
    uint64_t count = 0;
    query.outputCount = &count;
    ffxReturnCode_t result = functions.Query ? functions.Query(nullptr, &query.header) : FFX_API_RETURN_ERROR;
    QJsonArray versions;
    if (result == FFX_API_RETURN_OK && count > 0) {
        QList<uint64_t> ids(qsizetype(count), 0);
        QList<const char *> names(qsizetype(count), nullptr);
        query.versionIds = ids.data();
        query.versionNames = names.data();
        result = functions.Query(nullptr, &query.header);
        for (uint64_t i = 0; result == FFX_API_RETURN_OK && i < count; ++i)
            versions.append(QJsonObject { { QStringLiteral("id"), QString::number(ids[i]) },
                                          { QStringLiteral("name"), QString::fromUtf8(names[i] ? names[i] : "") } });
    }
    facts.insert(QStringLiteral("query_result"), double(result));
    facts.insert(QStringLiteral("versions"), versions);
    facts.insert(QStringLiteral("available"), result == FFX_API_RETURN_OK && !versions.isEmpty());
    if (versions.isEmpty())
        facts.insert(QStringLiteral("why"), QStringLiteral("the FFX loader offers no Vulkan upscaler"));
    closeFfxLoader(loader);
    return facts;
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

QJsonObject upscalerFacts(quint64 instance, quint64 physicalDevice, quint64 device, void *getInstanceProcAddr,
                          void *getDeviceProcAddr, const QString &moduleDir)
{
    QJsonObject out;
    const auto vkInstance = reinterpret_cast<VkInstance>(quintptr(instance));
    const auto vkPhysical = reinterpret_cast<VkPhysicalDevice>(quintptr(physicalDevice));
    const auto vkDevice = reinterpret_cast<VkDevice>(quintptr(device));
    const auto gipa = reinterpret_cast<PFN_vkGetInstanceProcAddr>(getInstanceProcAddr);
    const auto gdpa = reinterpret_cast<PFN_vkGetDeviceProcAddr>(getDeviceProcAddr);
#if defined(SRPSS_HAS_DLSS)
    out.insert(QStringLiteral("dlss"), vkInstance && vkPhysical && vkDevice && gipa && gdpa
                   ? dlssFacts(vkInstance, vkPhysical, vkDevice, reinterpret_cast<void *>(gipa),
                               reinterpret_cast<void *>(gdpa))
                   : QJsonObject { { QStringLiteral("built_in"), true }, { QStringLiteral("available"), false },
                                   { QStringLiteral("why"), QStringLiteral("no Vulkan device") } });
#else
    out.insert(QStringLiteral("dlss"), QJsonObject { { QStringLiteral("built_in"), false },
                                                     { QStringLiteral("available"), false } });
#endif
#if defined(SRPSS_HAS_FSR)
    out.insert(QStringLiteral("fsr"), vkPhysical && vkDevice && gdpa
                   ? fsrFacts(vkPhysical, vkDevice, gdpa, moduleDir)
                   : QJsonObject { { QStringLiteral("built_in"), true }, { QStringLiteral("available"), false },
                                   { QStringLiteral("why"), QStringLiteral("no Vulkan device") } });
#else
    out.insert(QStringLiteral("fsr"), QJsonObject { { QStringLiteral("built_in"), false },
                                                    { QStringLiteral("available"), false } });
#endif
    Q_UNUSED(vkInstance);
    Q_UNUSED(gipa);
    return out;
}

namespace {

// The benchmark's Vulkan entry points, from the loader's GIPA/GDPA (the core links no Vulkan library).
struct BenchVk
{
    PFN_vkGetPhysicalDeviceMemoryProperties memoryProperties = nullptr;
    PFN_vkGetPhysicalDeviceProperties properties = nullptr;
    PFN_vkGetPhysicalDeviceQueueFamilyProperties queueFamilies = nullptr;
    PFN_vkGetDeviceQueue getQueue = nullptr;
    PFN_vkCreateImage createImage = nullptr;
    PFN_vkDestroyImage destroyImage = nullptr;
    PFN_vkGetImageMemoryRequirements imageRequirements = nullptr;
    PFN_vkAllocateMemory allocate = nullptr;
    PFN_vkFreeMemory freeMemory = nullptr;
    PFN_vkBindImageMemory bind = nullptr;
    PFN_vkCreateImageView createView = nullptr;
    PFN_vkDestroyImageView destroyView = nullptr;
    PFN_vkCreateCommandPool createPool = nullptr;
    PFN_vkDestroyCommandPool destroyPool = nullptr;
    PFN_vkAllocateCommandBuffers allocateBuffers = nullptr;
    PFN_vkResetCommandBuffer resetBuffer = nullptr;
    PFN_vkBeginCommandBuffer begin = nullptr;
    PFN_vkEndCommandBuffer end = nullptr;
    PFN_vkCmdPipelineBarrier barrier = nullptr;
    PFN_vkCmdClearColorImage clear = nullptr;
    PFN_vkCreateQueryPool createQueries = nullptr;
    PFN_vkDestroyQueryPool destroyQueries = nullptr;
    PFN_vkCmdResetQueryPool resetQueries = nullptr;
    PFN_vkCmdWriteTimestamp timestamp = nullptr;
    PFN_vkGetQueryPoolResults queryResults = nullptr;
    PFN_vkCreateFence createFence = nullptr;
    PFN_vkDestroyFence destroyFence = nullptr;
    PFN_vkWaitForFences waitFences = nullptr;
    PFN_vkResetFences resetFences = nullptr;
    PFN_vkQueueSubmit submit = nullptr;

    bool load(VkInstance instance, VkDevice device, PFN_vkGetInstanceProcAddr gipa, PFN_vkGetDeviceProcAddr gdpa)
    {
#define SRPSS_BENCH_I(member, name)                                                                                   \
    member = reinterpret_cast<decltype(member)>(gipa(instance, name));                                                \
    if (!member)                                                                                                       \
        return false;
#define SRPSS_BENCH_D(member, name)                                                                                   \
    member = reinterpret_cast<decltype(member)>(gdpa(device, name));                                                  \
    if (!member)                                                                                                       \
        return false;
        SRPSS_BENCH_I(memoryProperties, "vkGetPhysicalDeviceMemoryProperties")
        SRPSS_BENCH_I(properties, "vkGetPhysicalDeviceProperties")
        SRPSS_BENCH_I(queueFamilies, "vkGetPhysicalDeviceQueueFamilyProperties")
        SRPSS_BENCH_D(getQueue, "vkGetDeviceQueue")
        SRPSS_BENCH_D(createImage, "vkCreateImage")
        SRPSS_BENCH_D(destroyImage, "vkDestroyImage")
        SRPSS_BENCH_D(imageRequirements, "vkGetImageMemoryRequirements")
        SRPSS_BENCH_D(allocate, "vkAllocateMemory")
        SRPSS_BENCH_D(freeMemory, "vkFreeMemory")
        SRPSS_BENCH_D(bind, "vkBindImageMemory")
        SRPSS_BENCH_D(createView, "vkCreateImageView")
        SRPSS_BENCH_D(destroyView, "vkDestroyImageView")
        SRPSS_BENCH_D(createPool, "vkCreateCommandPool")
        SRPSS_BENCH_D(destroyPool, "vkDestroyCommandPool")
        SRPSS_BENCH_D(allocateBuffers, "vkAllocateCommandBuffers")
        SRPSS_BENCH_D(resetBuffer, "vkResetCommandBuffer")
        SRPSS_BENCH_D(begin, "vkBeginCommandBuffer")
        SRPSS_BENCH_D(end, "vkEndCommandBuffer")
        SRPSS_BENCH_D(barrier, "vkCmdPipelineBarrier")
        SRPSS_BENCH_D(clear, "vkCmdClearColorImage")
        SRPSS_BENCH_D(createQueries, "vkCreateQueryPool")
        SRPSS_BENCH_D(destroyQueries, "vkDestroyQueryPool")
        SRPSS_BENCH_D(resetQueries, "vkCmdResetQueryPool")
        SRPSS_BENCH_D(timestamp, "vkCmdWriteTimestamp")
        SRPSS_BENCH_D(queryResults, "vkGetQueryPoolResults")
        SRPSS_BENCH_D(createFence, "vkCreateFence")
        SRPSS_BENCH_D(destroyFence, "vkDestroyFence")
        SRPSS_BENCH_D(waitFences, "vkWaitForFences")
        SRPSS_BENCH_D(resetFences, "vkResetFences")
        SRPSS_BENCH_D(submit, "vkQueueSubmit")
#undef SRPSS_BENCH_I
#undef SRPSS_BENCH_D
        return true;
    }
};

struct BenchImage
{
    VkImage image = VK_NULL_HANDLE;
    VkDeviceMemory memory = VK_NULL_HANDLE;
    VkImageView view = VK_NULL_HANDLE;
    VkFormat format = VK_FORMAT_UNDEFINED;
    uint32_t width = 0;
    uint32_t height = 0;
};

// A harness's GPU bench on a core device: its own command pool, fence and timestamp pool on one queue of the
// device's family. The caller keeps that queue idle (a hidden host that draws nothing meanwhile; the job queue).
class Bench
{
public:
    Bench(const BenchVk &vk, VkDevice device, VkPhysicalDevice physical)
        : m_vk(vk), m_device(device), m_physical(physical)
    {
    }
    ~Bench() { close(); }

    bool open(uint32_t family, uint32_t queueIndex, uint32_t queries, QString *error)
    {
        uint32_t familyCount = 0;
        m_vk.queueFamilies(m_physical, &familyCount, nullptr);
        QList<VkQueueFamilyProperties> families(qsizetype(familyCount), VkQueueFamilyProperties {});
        m_vk.queueFamilies(m_physical, &familyCount, families.data());
        if (family >= familyCount || families[family].timestampValidBits == 0) {
            *error = QStringLiteral("the queue family writes no timestamps");
            return false;
        }
        VkPhysicalDeviceProperties props = {};
        m_vk.properties(m_physical, &props);
        m_periodNs = double(props.limits.timestampPeriod);
        m_vk.memoryProperties(m_physical, &m_memory);
        m_vk.getQueue(m_device, family, queueIndex, &m_queue);
        VkCommandPoolCreateInfo pool = { VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO };
        pool.flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT;
        pool.queueFamilyIndex = family;
        VkFenceCreateInfo fence = { VK_STRUCTURE_TYPE_FENCE_CREATE_INFO };
        VkQueryPoolCreateInfo query = { VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO };
        query.queryType = VK_QUERY_TYPE_TIMESTAMP;
        query.queryCount = queries;
        m_queries = queries;
        if (!m_queue || m_vk.createPool(m_device, &pool, nullptr, &m_pool) != VK_SUCCESS
            || m_vk.createFence(m_device, &fence, nullptr, &m_fence) != VK_SUCCESS
            || m_vk.createQueries(m_device, &query, nullptr, &m_queryPool) != VK_SUCCESS) {
            *error = QStringLiteral("the bench's queue, pool, fence or timestamps could not be made");
            return false;
        }
        VkCommandBufferAllocateInfo allocate = { VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO };
        allocate.commandPool = m_pool;
        allocate.level = VK_COMMAND_BUFFER_LEVEL_PRIMARY;
        allocate.commandBufferCount = 1;
        if (m_vk.allocateBuffers(m_device, &allocate, &m_cb) != VK_SUCCESS) {
            *error = QStringLiteral("the bench's command buffer could not be allocated");
            return false;
        }
        return true;
    }

    void close()
    {
        if (m_queryPool)
            m_vk.destroyQueries(m_device, m_queryPool, nullptr);
        if (m_fence)
            m_vk.destroyFence(m_device, m_fence, nullptr);
        if (m_pool)
            m_vk.destroyPool(m_device, m_pool, nullptr);
        m_queryPool = VK_NULL_HANDLE;
        m_fence = VK_NULL_HANDLE;
        m_pool = VK_NULL_HANDLE;
        m_cb = VK_NULL_HANDLE;
    }

    bool makeImage(VkFormat format, uint32_t width, uint32_t height, BenchImage *out)
    {
        *out = BenchImage {};
        out->format = format;
        out->width = width;
        out->height = height;
        VkImageCreateInfo info = { VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO };
        info.imageType = VK_IMAGE_TYPE_2D;
        info.format = format;
        info.extent = { width, height, 1 };
        info.mipLevels = 1;
        info.arrayLayers = 1;
        info.samples = VK_SAMPLE_COUNT_1_BIT;
        info.tiling = VK_IMAGE_TILING_OPTIMAL;
        info.usage = VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_STORAGE_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT
            | VK_IMAGE_USAGE_TRANSFER_SRC_BIT;
        info.sharingMode = VK_SHARING_MODE_EXCLUSIVE;
        info.initialLayout = VK_IMAGE_LAYOUT_UNDEFINED;
        if (m_vk.createImage(m_device, &info, nullptr, &out->image) != VK_SUCCESS)
            return false;
        VkMemoryRequirements needs = {};
        m_vk.imageRequirements(m_device, out->image, &needs);
        uint32_t type = UINT32_MAX;
        for (uint32_t i = 0; i < m_memory.memoryTypeCount; ++i) {
            if ((needs.memoryTypeBits & (1u << i))
                && (m_memory.memoryTypes[i].propertyFlags & VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT)) {
                type = i;
                break;
            }
        }
        VkMemoryAllocateInfo allocate = { VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO };
        allocate.allocationSize = needs.size;
        allocate.memoryTypeIndex = type;
        if (type == UINT32_MAX || m_vk.allocate(m_device, &allocate, nullptr, &out->memory) != VK_SUCCESS
            || m_vk.bind(m_device, out->image, out->memory, 0) != VK_SUCCESS)
            return false;
        VkImageViewCreateInfo view = { VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO };
        view.image = out->image;
        view.viewType = VK_IMAGE_VIEW_TYPE_2D;
        view.format = format;
        view.subresourceRange = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1 };
        return m_vk.createView(m_device, &view, nullptr, &out->view) == VK_SUCCESS;
    }

    void dropImage(BenchImage &image)
    {
        if (image.view)
            m_vk.destroyView(m_device, image.view, nullptr);
        if (image.image)
            m_vk.destroyImage(m_device, image.image, nullptr);
        if (image.memory)
            m_vk.freeMemory(m_device, image.memory, nullptr);
        image = BenchImage {};
    }

    VkCommandBuffer begin()
    {
        m_vk.resetBuffer(m_cb, 0);
        VkCommandBufferBeginInfo info = { VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO };
        info.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
        m_vk.begin(m_cb, &info);
        return m_cb;
    }

    bool submit(QString *error)
    {
        m_vk.end(m_cb);
        VkSubmitInfo info = { VK_STRUCTURE_TYPE_SUBMIT_INFO };
        info.commandBufferCount = 1;
        info.pCommandBuffers = &m_cb;
        m_vk.resetFences(m_device, 1, &m_fence);
        if (m_vk.submit(m_queue, 1, &info, m_fence) != VK_SUCCESS) {
            *error = QStringLiteral("the bench's submit failed");
            return false;
        }
        if (m_vk.waitFences(m_device, 1, &m_fence, VK_TRUE, 20ull * 1000 * 1000 * 1000) != VK_SUCCESS) {
            *error = QStringLiteral("the bench's work did not finish within 20 s");
            return false;
        }
        return true;
    }

    // Inputs cleared, then sampled (SHADER_READ_ONLY_OPTIMAL); the output cleared, then storage (GENERAL): the
    // states both upscalers expect at their evaluation and return them in.
    void prepare(const QList<BenchImage *> &inputs, const BenchImage &output)
    {
        QList<VkImageMemoryBarrier> toTransfer;
        for (const BenchImage *i : inputs)
            toTransfer.append(layout(i->image, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 0,
                                     VK_ACCESS_TRANSFER_WRITE_BIT));
        toTransfer.append(layout(output.image, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 0,
                                 VK_ACCESS_TRANSFER_WRITE_BIT));
        m_vk.barrier(m_cb, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, nullptr, 0,
                     nullptr, uint32_t(toTransfer.size()), toTransfer.data());
        const VkImageSubresourceRange range = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1 };
        VkClearColorValue values[3] = {};
        values[0].float32[0] = 0.45f;
        values[0].float32[1] = 0.38f;
        values[0].float32[2] = 0.30f;
        values[0].float32[3] = 1.0f;
        values[1].float32[0] = 0.5f;
        for (qsizetype i = 0; i < inputs.size(); ++i)
            m_vk.clear(m_cb, inputs[i]->image, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, &values[qMin<qsizetype>(i, 2)],
                       1, &range);
        m_vk.clear(m_cb, output.image, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, &values[2], 1, &range);
        QList<VkImageMemoryBarrier> toUse;
        for (const BenchImage *i : inputs)
            toUse.append(layout(i->image, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
                                VK_ACCESS_TRANSFER_WRITE_BIT, VK_ACCESS_SHADER_READ_BIT));
        toUse.append(layout(output.image, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_GENERAL,
                            VK_ACCESS_TRANSFER_WRITE_BIT, VK_ACCESS_SHADER_READ_BIT | VK_ACCESS_SHADER_WRITE_BIT));
        m_vk.barrier(m_cb, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, 0, 0, nullptr, 0,
                     nullptr, uint32_t(toUse.size()), toUse.data());
    }

    void resetQueries() { m_vk.resetQueries(m_cb, m_queryPool, 0, m_queries); }
    void stamp(uint32_t index, bool end)
    {
        m_vk.timestamp(m_cb, end ? VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT : VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,
                       m_queryPool, index);
    }
    // Between evaluations: every write finished and visible before the next one starts (no overlap in the timing).
    void serialise()
    {
        VkMemoryBarrier memory = { VK_STRUCTURE_TYPE_MEMORY_BARRIER };
        memory.srcAccessMask = VK_ACCESS_MEMORY_WRITE_BIT;
        memory.dstAccessMask = VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT;
        m_vk.barrier(m_cb, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0, 1, &memory, 0,
                     nullptr, 0, nullptr);
    }
    // Each pair's GPU time in ms (begin at 2i, end at 2i+1); empty when the results are unavailable.
    QList<double> durations(uint32_t pairs)
    {
        QList<quint64> raw(qsizetype(pairs) * 2, 0);
        if (m_vk.queryResults(m_device, m_queryPool, 0, pairs * 2, size_t(raw.size()) * sizeof(quint64), raw.data(),
                              sizeof(quint64), VK_QUERY_RESULT_64_BIT | VK_QUERY_RESULT_WAIT_BIT)
            != VK_SUCCESS)
            return {};
        QList<double> out;
        for (uint32_t i = 0; i < pairs; ++i)
            out.append(double(raw[2 * i + 1] - raw[2 * i]) * m_periodNs / 1.0e6);
        return out;
    }

private:
    static VkImageMemoryBarrier layout(VkImage image, VkImageLayout from, VkImageLayout to, VkAccessFlags src,
                                       VkAccessFlags dst)
    {
        VkImageMemoryBarrier b = { VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER };
        b.srcAccessMask = src;
        b.dstAccessMask = dst;
        b.oldLayout = from;
        b.newLayout = to;
        b.srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
        b.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
        b.image = image;
        b.subresourceRange = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1 };
        return b;
    }

    const BenchVk &m_vk;
    VkDevice m_device = VK_NULL_HANDLE;
    VkPhysicalDevice m_physical = VK_NULL_HANDLE;
    VkPhysicalDeviceMemoryProperties m_memory = {};
    VkQueue m_queue = VK_NULL_HANDLE;
    VkCommandPool m_pool = VK_NULL_HANDLE;
    VkCommandBuffer m_cb = VK_NULL_HANDLE;
    VkFence m_fence = VK_NULL_HANDLE;
    VkQueryPool m_queryPool = VK_NULL_HANDLE;
    uint32_t m_queries = 0;
    double m_periodNs = 1.0;
};

// Halton(2, 3): the sub-pixel jitter the upscalers expect (0 .. 1; the caller centres it).
float halton(int index, int base)
{
    float f = 1.0f;
    float r = 0.0f;
    for (int i = index; i > 0; i /= base) {
        f /= float(base);
        r += f * float(i % base);
    }
    return r;
}

QJsonObject timing(QList<double> ms, int warmup)
{
    QJsonObject out;
    if (ms.size() <= warmup)
        return out;
    ms = ms.mid(warmup);
    std::sort(ms.begin(), ms.end());
    const auto at = [&ms](double q) { return ms[qMin<qsizetype>(ms.size() - 1, qsizetype(q * double(ms.size())))]; };
    out.insert(QStringLiteral("median_ms"), at(0.5));
    out.insert(QStringLiteral("p90_ms"), at(0.9));
    out.insert(QStringLiteral("min_ms"), ms.first());
    out.insert(QStringLiteral("samples"), double(ms.size()));
    return out;
}

struct BenchTargets
{
    BenchImage color;
    BenchImage depth;
    BenchImage motion;
    BenchImage output;
};

bool makeTargets(Bench &bench, uint32_t renderWidth, uint32_t renderHeight, uint32_t outWidth, uint32_t outHeight,
                 BenchTargets *t)
{
    return bench.makeImage(VK_FORMAT_R16G16B16A16_SFLOAT, renderWidth, renderHeight, &t->color)
        && bench.makeImage(VK_FORMAT_R32_SFLOAT, renderWidth, renderHeight, &t->depth)
        && bench.makeImage(VK_FORMAT_R16G16_SFLOAT, renderWidth, renderHeight, &t->motion)
        && bench.makeImage(VK_FORMAT_R16G16B16A16_SFLOAT, outWidth, outHeight, &t->output);
}

void dropTargets(Bench &bench, BenchTargets &t)
{
    bench.dropImage(t.color);
    bench.dropImage(t.depth);
    bench.dropImage(t.motion);
    bench.dropImage(t.output);
}

#if defined(SRPSS_HAS_DLSS)
SrpssNgxImage ngxImage(const BenchImage &image, bool readWrite)
{
    return SrpssNgxImage { reinterpret_cast<void *>(image.image), reinterpret_cast<void *>(image.view),
                           unsigned(image.format), image.width, image.height, readWrite ? 1 : 0 };
}

// NVSDK_NGX_DLSS_Feature_Flags (nvsdk_ngx_defs.h; the bridge owns NGX's headers).
constexpr int kDlssMvLowRes = 1 << 1;
constexpr int kDlssAutoExposure = 1 << 6;

QJsonObject dlssRun(Bench &bench, void *device, int quality, int model, const QString &name, uint32_t outWidth,
                    uint32_t outHeight, int frames, int warmup)
{
    const Bridge &b = bridge();
    QJsonObject run { { QStringLiteral("method"), QStringLiteral("dlss") }, { QStringLiteral("quality"), name } };
    SrpssNgxOptimal optimal = {};
    if (!b.optimal(device, outWidth, outHeight, quality, &optimal) || !optimal.render_width) {
        run.insert(QStringLiteral("error"), QStringLiteral("no optimal settings (%1)").arg(hexResult(optimal.result)));
        return run;
    }
    const uint32_t rw = optimal.render_width;
    const uint32_t rh = optimal.render_height;
    run.insert(QStringLiteral("render_size"), QJsonArray { double(rw), double(rh) });
    BenchTargets t;
    QString error;
    if (!makeTargets(bench, rw, rh, outWidth, outHeight, &t)) {
        dropTargets(bench, t);
        run.insert(QStringLiteral("error"), QStringLiteral("the bench's images could not be made"));
        return run;
    }
    VkCommandBuffer cb = bench.begin();
    bench.prepare({ &t.color, &t.depth, &t.motion }, t.output);
    unsigned created = 0;
    QElapsedTimer clock;
    clock.start();
    char ran = 0;
    void *feature = b.create(device, cb, rw, rh, outWidth, outHeight, quality, kDlssMvLowRes | kDlssAutoExposure,
                             model, &ran, &created);
    run.insert(QStringLiteral("model"), ran ? QString(QChar(ran)) : QString());
    const bool setUp = bench.submit(&error);
    run.insert(QStringLiteral("create_ms"), double(clock.nsecsElapsed()) / 1.0e6);
    run.insert(QStringLiteral("create_result"), hexResult(created));
    if (feature && setUp) {
        const SrpssNgxImage color = ngxImage(t.color, false);
        const SrpssNgxImage depth = ngxImage(t.depth, false);
        const SrpssNgxImage motion = ngxImage(t.motion, false);
        const SrpssNgxImage output = ngxImage(t.output, true);
        const int phases = qMax(8, int(ceil(8.0 * double(outWidth) * outHeight / (double(rw) * rh))));
        cb = bench.begin();
        bench.resetQueries();
        unsigned evaluated = 1;
        for (int i = 0; i < frames; ++i) {
            bench.stamp(uint32_t(2 * i), false);
            const unsigned result = b.evaluate(device, cb, feature, &color, &depth, &motion, &output, rw, rh, 0, 0,
                                               0, 0, halton(i % phases + 1, 2) - 0.5f, halton(i % phases + 1, 3) - 0.5f,
                                               1.0f, 1.0f, i == 0 ? 1 : 0, 1000.0f / 60.0f);
            if (result != 1)
                evaluated = result;
            bench.stamp(uint32_t(2 * i + 1), true);
            bench.serialise();
        }
        if (bench.submit(&error))
            run.insert(QStringLiteral("evaluate"), timing(bench.durations(uint32_t(frames)), warmup));
        run.insert(QStringLiteral("evaluate_result"), hexResult(evaluated));
    }
    if (!error.isEmpty())
        run.insert(QStringLiteral("error"), error);
    b.release(feature);
    dropTargets(bench, t);
    return run;
}
#endif

#if defined(SRPSS_HAS_FSR)
FfxApiResource ffxImage(const BenchImage &image, uint32_t format, bool output)
{
    FfxApiResourceDescription desc = {};
    desc.type = FFX_API_RESOURCE_TYPE_TEXTURE2D;
    desc.format = format;
    desc.width = image.width;
    desc.height = image.height;
    desc.depth = 1;
    desc.mipCount = 1;
    desc.flags = FFX_API_RESOURCE_FLAGS_NONE;
    desc.usage = output ? uint32_t(FFX_API_RESOURCE_USAGE_UAV) : uint32_t(FFX_API_RESOURCE_USAGE_READ_ONLY);
    return ffxApiGetResourceVK(reinterpret_cast<void *>(image.image), desc,
                               output ? FFX_API_RESOURCE_STATE_UNORDERED_ACCESS : FFX_API_RESOURCE_STATE_COMPUTE_READ);
}

QJsonObject fsrRun(Bench &bench, const ffxFunctions &f, VkPhysicalDevice physical, VkDevice device,
                   PFN_vkGetDeviceProcAddr gdpa, uint32_t quality, const QString &name, uint32_t outWidth,
                   uint32_t outHeight, int frames, int warmup)
{
    QJsonObject run { { QStringLiteral("method"), QStringLiteral("fsr") }, { QStringLiteral("quality"), name } };
    ffxCreateBackendVKDesc backend = {};
    backend.header.type = FFX_API_CREATE_CONTEXT_DESC_TYPE_BACKEND_VK;
    backend.deviceContext = VkDeviceContext { device, physical, gdpa };
    ffxCreateContextDescUpscale create = {};
    create.header.type = FFX_API_CREATE_CONTEXT_DESC_TYPE_UPSCALE;
    create.header.pNext = &backend.header;
    create.flags = FFX_UPSCALE_ENABLE_AUTO_EXPOSURE;
    create.maxRenderSize = { outWidth, outHeight };
    create.maxUpscaleSize = { outWidth, outHeight };
    ffxContext context = nullptr;
    QElapsedTimer clock;
    clock.start();
    const ffxReturnCode_t made = f.CreateContext(&context, &create.header, nullptr);
    run.insert(QStringLiteral("create_ms"), double(clock.nsecsElapsed()) / 1.0e6);
    run.insert(QStringLiteral("create_result"), double(made));
    if (made != FFX_API_RETURN_OK || !context) {
        run.insert(QStringLiteral("error"), QStringLiteral("the FSR context could not be created"));
        return run;
    }
    ffxQueryGetProviderVersion version = {};
    version.header.type = FFX_API_QUERY_DESC_TYPE_GET_PROVIDER_VERSION;
    if (f.Query(&context, &version.header) == FFX_API_RETURN_OK && version.versionName)
        run.insert(QStringLiteral("version"), QString::fromUtf8(version.versionName));
    uint32_t rw = outWidth;
    uint32_t rh = outHeight;
    ffxQueryDescUpscaleGetRenderResolutionFromQualityMode size = {};
    size.header.type = FFX_API_QUERY_DESC_TYPE_UPSCALE_GETRENDERRESOLUTIONFROMQUALITYMODE;
    size.displayWidth = outWidth;
    size.displayHeight = outHeight;
    size.qualityMode = quality;
    size.pOutRenderWidth = &rw;
    size.pOutRenderHeight = &rh;
    f.Query(&context, &size.header);
    run.insert(QStringLiteral("render_size"), QJsonArray { double(rw), double(rh) });
    int32_t phases = 8;
    ffxQueryDescUpscaleGetJitterPhaseCount phase = {};
    phase.header.type = FFX_API_QUERY_DESC_TYPE_UPSCALE_GETJITTERPHASECOUNT;
    phase.renderWidth = rw;
    phase.displayWidth = outWidth;
    phase.pOutPhaseCount = &phases;
    f.Query(&context, &phase.header);
    BenchTargets t;
    QString error;
    if (makeTargets(bench, rw, rh, outWidth, outHeight, &t)) {
        bench.begin();
        bench.prepare({ &t.color, &t.depth, &t.motion }, t.output);
        if (bench.submit(&error)) {
            VkCommandBuffer cb = bench.begin();
            bench.resetQueries();
            ffxReturnCode_t dispatched = FFX_API_RETURN_OK;
            for (int i = 0; i < frames; ++i) {
                bench.stamp(uint32_t(2 * i), false);
                float jx = 0.0f;
                float jy = 0.0f;
                ffxQueryDescUpscaleGetJitterOffset jitter = {};
                jitter.header.type = FFX_API_QUERY_DESC_TYPE_UPSCALE_GETJITTEROFFSET;
                jitter.index = i;
                jitter.phaseCount = qMax<int32_t>(1, phases);
                jitter.pOutX = &jx;
                jitter.pOutY = &jy;
                f.Query(&context, &jitter.header);
                ffxDispatchDescUpscale d = {};
                d.header.type = FFX_API_DISPATCH_DESC_TYPE_UPSCALE;
                d.commandList = reinterpret_cast<void *>(cb);
                d.color = ffxImage(t.color, FFX_API_SURFACE_FORMAT_R16G16B16A16_FLOAT, false);
                d.depth = ffxImage(t.depth, FFX_API_SURFACE_FORMAT_R32_FLOAT, false);
                d.motionVectors = ffxImage(t.motion, FFX_API_SURFACE_FORMAT_R16G16_FLOAT, false);
                d.output = ffxImage(t.output, FFX_API_SURFACE_FORMAT_R16G16B16A16_FLOAT, true);
                d.jitterOffset = { jx, jy };
                d.motionVectorScale = { 1.0f, 1.0f };
                d.renderSize = { rw, rh };
                d.upscaleSize = { outWidth, outHeight };
                d.enableSharpening = false;
                d.frameTimeDelta = 1000.0f / 60.0f;
                d.preExposure = 1.0f;
                d.reset = i == 0;
                d.cameraNear = 0.1f;
                d.cameraFar = 1000.0f;
                d.cameraFovAngleVertical = 1.0f;
                d.viewSpaceToMetersFactor = 1.0f;
                const ffxReturnCode_t result = f.Dispatch(&context, &d.header);
                if (result != FFX_API_RETURN_OK)
                    dispatched = result;
                bench.stamp(uint32_t(2 * i + 1), true);
                bench.serialise();
            }
            if (bench.submit(&error))
                run.insert(QStringLiteral("evaluate"), timing(bench.durations(uint32_t(frames)), warmup));
            run.insert(QStringLiteral("evaluate_result"), double(dispatched));
        }
    } else {
        error = QStringLiteral("the bench's images could not be made");
    }
    if (!error.isEmpty())
        run.insert(QStringLiteral("error"), error);
    f.DestroyContext(&context, nullptr);
    dropTargets(bench, t);
    return run;
}
#endif

} // namespace

namespace {
// P3/P4: NGX is not thread safe (the SDK guide 5.2.4) and FFX's loader keeps process state, so each method's calls run
// under its own process lock (UpscaleCallScope).
QMutex *const g_upscaleCalls = new QMutex[kUpscaleMethodCount];
QMutex &g_driverTurn = *new QMutex;                // UpscaleDriverScope's: taken before NGX's, never after it
QAtomicInteger<int> g_upscaleWaitReady { 0 };      // stage_control upscale_wait_ready
QAtomicInteger<int> g_upscaleLiftOnly { 0 };       // stage_control upscale_lift_only
QAtomicInteger<int> g_upscaleRefuse { 0 };         // stage_control upscale_refuse_feature (ABI 89)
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
        if (it->state != UpscaleHold::Pending || g_upscaleWaitReady.loadAcquire() == 0) {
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

void setUpscaleWaitReady(bool wait) { g_upscaleWaitReady.storeRelease(wait ? 1 : 0); }
bool upscaleWaitReady() { return g_upscaleWaitReady.loadAcquire() != 0; }
void setUpscaleLiftOnly(bool lift) { g_upscaleLiftOnly.storeRelease(lift ? 1 : 0); }
bool upscaleLiftOnly() { return g_upscaleLiftOnly.loadAcquire() != 0; }
void setUpscaleRefuseFeature(bool refuse) { g_upscaleRefuse.storeRelease(refuse ? 1 : 0); }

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
                         { QStringLiteral("wait_ready"), g_upscaleWaitReady.loadAcquire() != 0 },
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
    if (!b.create || render.isEmpty() || out.isEmpty() || g_upscaleRefuse.loadAcquire() != 0)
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
    if (g_upscaleRefuse.loadAcquire() != 0) {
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

QJsonObject upscalerBenchmark(quint64 instance, quint64 physicalDevice, quint64 device, void *getInstanceProcAddr,
                              void *getDeviceProcAddr, quint32 family, quint32 queueIndex, int outWidth,
                              int outHeight, int frames, int dlssModel)
{
    Q_UNUSED(dlssModel)    // a core without DLSS
    QJsonObject out { { QStringLiteral("output_size"), QJsonArray { double(outWidth), double(outHeight) } } };
    const auto vkInstance = reinterpret_cast<VkInstance>(quintptr(instance));
    const auto vkPhysical = reinterpret_cast<VkPhysicalDevice>(quintptr(physicalDevice));
    const auto vkDevice = reinterpret_cast<VkDevice>(quintptr(device));
    const auto gipa = reinterpret_cast<PFN_vkGetInstanceProcAddr>(getInstanceProcAddr);
    const auto gdpa = reinterpret_cast<PFN_vkGetDeviceProcAddr>(getDeviceProcAddr);
    frames = qBound(16, frames, 512);
    const int warmup = qMin(16, frames / 4);
    out.insert(QStringLiteral("frames"), double(frames));
    out.insert(QStringLiteral("warmup"), double(warmup));
    out.insert(QStringLiteral("queue"), QJsonArray { double(family), double(queueIndex) });
    BenchVk vk;
    if (!vkInstance || !vkPhysical || !vkDevice || !gipa || !gdpa || outWidth < 64 || outHeight < 64
        || !vk.load(vkInstance, vkDevice, gipa, gdpa)) {
        out.insert(QStringLiteral("error"), QStringLiteral("no Vulkan device, entry points or output size"));
        return out;
    }
    Bench bench(vk, vkDevice, vkPhysical);
    QString error;
    if (!bench.open(family, queueIndex, uint32_t(frames) * 2, &error)) {
        out.insert(QStringLiteral("error"), error);
        return out;
    }
    QJsonArray runs;
    const auto ow = uint32_t(outWidth);
    const auto oh = uint32_t(outHeight);
#if defined(SRPSS_HAS_DLSS)
    {
        const Bridge &b = bridge();
        UpscaleCallScope calls(UpscaleMethod::Dlss, false);   // the bench's NGX run, whole
        unsigned init = 0;
        if (b.init && b.init(vkInstance, vkPhysical, vkDevice, reinterpret_cast<void *>(gipa),
                             reinterpret_cast<void *>(gdpa), WidePath { coreModuleDir() }.text,
                             WidePath { ngxDataPath() }.text, &init)) {
            // NVSDK_NGX_PerfQuality_Value: DLAA 5, MaxQuality 2, Balanced 1, MaxPerf 0, UltraPerformance 3.
            const struct
            {
                int quality;
                const char *name;
            } modes[] = { { 5, "dlaa" }, { 2, "quality" }, { 1, "balanced" }, { 0, "performance" },
                          { 3, "ultra_performance" } };
            for (const auto &mode : modes)
                runs.append(dlssRun(bench, vkDevice, mode.quality, dlssModel, QString::fromLatin1(mode.name), ow, oh,
                                    frames, warmup));
            b.shutdown(vkDevice);
        } else {
            runs.append(QJsonObject {
                { QStringLiteral("method"), QStringLiteral("dlss") },
                { QStringLiteral("error"),
                  b.init ? QStringLiteral("NGX did not initialise (%1)").arg(hexResult(init)) : b.why } });
        }
    }
#endif
#if defined(SRPSS_HAS_FSR)
    {
        ffxFunctions functions = {};
        void *loader = openFfxLoader(coreModuleDir(), &functions, nullptr);
        if (loader) {
            const struct
            {
                uint32_t quality;
                const char *name;
            } modes[] = { { FFX_UPSCALE_QUALITY_MODE_NATIVEAA, "native_aa" },
                          { FFX_UPSCALE_QUALITY_MODE_QUALITY, "quality" },
                          { FFX_UPSCALE_QUALITY_MODE_BALANCED, "balanced" },
                          { FFX_UPSCALE_QUALITY_MODE_PERFORMANCE, "performance" },
                          { FFX_UPSCALE_QUALITY_MODE_ULTRA_PERFORMANCE, "ultra_performance" } };
            for (const auto &mode : modes)
                runs.append(fsrRun(bench, functions, vkPhysical, vkDevice, gdpa, mode.quality,
                                   QString::fromLatin1(mode.name), ow, oh, frames, warmup));
            closeFfxLoader(loader);
        } else {
            runs.append(QJsonObject { { QStringLiteral("method"), QStringLiteral("fsr") },
                                      { QStringLiteral("error"), QStringLiteral("no FFX loader beside the module") } });
        }
    }
#endif
    bench.close();
    out.insert(QStringLiteral("runs"), runs);
    return out;
}

} // namespace srpss_core
