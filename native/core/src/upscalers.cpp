// The upscalers (19 Dec 2026): see upscalers.h and Docs/Guides/Upscalers_DLSS_FSR.md.
#include "upscalers.h"

#include <QtCore/QDir>
#include <QtCore/QFileInfo>
#include <QtCore/QJsonArray>
#include <QtCore/QStandardPaths>

#include <vulkan/vulkan.h>

#include <QtCore/QList>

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
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <ffx_api.h>
#include <ffx_api_loader.h>
#include <vk/ffx_api_vk.h>
#include <ffx_upscale.h>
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

// The NGX bridge (ngx_bridge.h), loaded once from the module's folder and kept for the process; null when absent.
struct Bridge
{
    SrpssNgxInstanceExtensionsFn instanceExtensions = nullptr;
    SrpssNgxDeviceExtensionsFn deviceExtensions = nullptr;
    SrpssNgxFactsFn facts = nullptr;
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
        if (!b.instanceExtensions || !b.deviceExtensions || !b.facts)
            b.why = QStringLiteral("the NGX bridge lacks an entry point");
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
    b.facts(instance, physical, device, gipa, gdpa, moduleDir.text, dataPath.text, &out);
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
    const QString loaderPath = QDir(moduleDir).filePath(QStringLiteral("amd_fidelityfx_loader_vk.dll"));
    HMODULE loader = LoadLibraryW(reinterpret_cast<LPCWSTR>(QDir::toNativeSeparators(loaderPath).utf16()));
    if (!loader) {
        facts.insert(QStringLiteral("available"), false);
        facts.insert(QStringLiteral("why"), QStringLiteral("amd_fidelityfx_loader_vk.dll is not beside the module"));
        return facts;
    }
    ffxFunctions functions = {};
    ffxLoadFunctions(&functions, loader);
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
    FreeLibrary(loader);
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

QByteArrayList upscalerDeviceExtensions(quint64 instance, quint64 physicalDevice, void *getInstanceProcAddr)
{
    Q_UNUSED(getInstanceProcAddr);
#if defined(SRPSS_HAS_DLSS)
    const Bridge &b = bridge();
    SrpssNgxNames list = {};
    if (b.deviceExtensions && b.deviceExtensions(reinterpret_cast<void *>(quintptr(instance)),
                                                 reinterpret_cast<void *>(quintptr(physicalDevice)),
                                                 WidePath { ngxDataPath() }.text, &list))
        return names(list);
#else
    Q_UNUSED(instance);
    Q_UNUSED(physicalDevice);
#endif
    return {};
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

} // namespace srpss_core
