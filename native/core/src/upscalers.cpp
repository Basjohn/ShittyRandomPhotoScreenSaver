// The upscalers (19 Dec 2026): see upscalers.h and Docs/Guides/Upscalers_DLSS_FSR.md.
#include "upscalers.h"

#include <QtCore/QDir>
#include <QtCore/QJsonArray>
#include <QtCore/QStandardPaths>

#include <vulkan/vulkan.h>

#include <QtCore/QList>

#if defined(SRPSS_HAS_DLSS)
#include <nvsdk_ngx_vk.h>
#include <nvsdk_ngx_helpers_vk.h>
#endif

#if defined(SRPSS_HAS_FSR)
#define WIN32_LEAN_AND_MEAN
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

// NGX's project identity for an application without an NVIDIA-issued id (a custom engine; nvsdk_ngx_defs.h).
constexpr char kProjectId[] = "6f1d2c84-93b7-4e0a-a5c1-3e8b9d27f416";
constexpr char kEngineVersion[] = "1.0";

// A path as NGX's wide string, in a fixed buffer: the core imports nothing from msvcp140 (the import check: the
// process's copy is shiboken6's), so no std::wstring or std::vector here.
struct WidePath
{
    wchar_t text[1024] = {};
    explicit WidePath(const QString &path = QString())
    {
        const QString native = QDir::toNativeSeparators(path).left(1023);
        text[native.toWCharArray(text)] = 0;
    }
    bool empty() const { return text[0] == 0; }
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

struct Discovery
{
    WidePath dataPath { ngxDataPath() };
    WidePath moduleDir;
    const wchar_t *paths[1] = { nullptr };
    NVSDK_NGX_FeatureCommonInfo common = {};
    NVSDK_NGX_FeatureDiscoveryInfo info = {};

    explicit Discovery(const QString &dir = QString())
        : moduleDir(dir)
    {
        if (!moduleDir.empty()) {           // NGX looks for nvngx_dlss there as well as beside the executable
            paths[0] = moduleDir.text;
            common.PathListInfo.Path = paths;
            common.PathListInfo.Length = 1;
        }
        info.SDKVersion = NVSDK_NGX_Version_API;
        info.FeatureID = NVSDK_NGX_Feature_SuperSampling;
        info.Identifier.IdentifierType = NVSDK_NGX_Application_Identifier_Type_Project_Id;
        info.Identifier.v.ProjectDesc.ProjectId = kProjectId;
        info.Identifier.v.ProjectDesc.EngineType = NVSDK_NGX_ENGINE_TYPE_CUSTOM;
        info.Identifier.v.ProjectDesc.EngineVersion = kEngineVersion;
        info.ApplicationDataPath = dataPath.text;
        info.FeatureInfo = &common;
    }
};

QJsonObject dlssFacts(VkInstance instance, VkPhysicalDevice physical, VkDevice device,
                      PFN_vkGetInstanceProcAddr gipa, PFN_vkGetDeviceProcAddr gdpa, const QString &moduleDir)
{
    QJsonObject facts { { QStringLiteral("built_in"), true }, { QStringLiteral("sdk"), QStringLiteral("310.9.16") } };
    Discovery discovery(moduleDir);
    NVSDK_NGX_FeatureRequirement requirement = {};
    const NVSDK_NGX_Result supported = NVSDK_NGX_VULKAN_GetFeatureRequirements(instance, physical, &discovery.info,
                                                                               &requirement);
    facts.insert(QStringLiteral("requirements_result"), hexResult(quint32(supported)));
    facts.insert(QStringLiteral("feature_supported_bits"), double(quint32(requirement.FeatureSupported)));
    const NVSDK_NGX_Result init = NVSDK_NGX_VULKAN_Init_with_ProjectID(
        kProjectId, NVSDK_NGX_ENGINE_TYPE_CUSTOM, kEngineVersion, discovery.dataPath.text, instance, physical,
        device, gipa, gdpa, &discovery.common, NVSDK_NGX_Version_API);
    facts.insert(QStringLiteral("init_result"), hexResult(quint32(init)));
    if (NVSDK_NGX_FAILED(init)) {
        facts.insert(QStringLiteral("available"), false);
        facts.insert(QStringLiteral("why"), QStringLiteral("NGX did not initialise on this device"));
        return facts;
    }
    NVSDK_NGX_Parameter *parameters = nullptr;
    const NVSDK_NGX_Result got = NVSDK_NGX_VULKAN_GetCapabilityParameters(&parameters);
    int available = 0, needsDriver = 0, major = 0, minor = 0, initResult = 0;
    if (NVSDK_NGX_SUCCEED(got) && parameters) {
        NVSDK_NGX_Parameter_GetI(parameters, NVSDK_NGX_Parameter_SuperSampling_Available, &available);
        NVSDK_NGX_Parameter_GetI(parameters, NVSDK_NGX_Parameter_SuperSampling_NeedsUpdatedDriver, &needsDriver);
        NVSDK_NGX_Parameter_GetI(parameters, NVSDK_NGX_Parameter_SuperSampling_MinDriverVersionMajor, &major);
        NVSDK_NGX_Parameter_GetI(parameters, NVSDK_NGX_Parameter_SuperSampling_MinDriverVersionMinor, &minor);
        NVSDK_NGX_Parameter_GetI(parameters, NVSDK_NGX_Parameter_SuperSampling_FeatureInitResult, &initResult);
        NVSDK_NGX_VULKAN_DestroyParameters(parameters);
    }
    facts.insert(QStringLiteral("capability_result"), hexResult(quint32(got)));
    facts.insert(QStringLiteral("available"), available != 0);
    facts.insert(QStringLiteral("needs_updated_driver"), needsDriver != 0);
    facts.insert(QStringLiteral("min_driver"), QStringLiteral("%1.%2").arg(major).arg(minor));
    facts.insert(QStringLiteral("feature_init_result"), hexResult(quint32(initResult)));
    if (!available)
        facts.insert(QStringLiteral("why"), needsDriver ? QStringLiteral("the driver is older than DLSS needs")
                                                        : QStringLiteral("NGX reports Super Resolution unavailable"));
    NVSDK_NGX_VULKAN_Shutdown1(device);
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
    QByteArrayList out;
#if defined(SRPSS_HAS_DLSS)
    Discovery discovery;
    uint32_t count = 0;
    VkExtensionProperties *properties = nullptr;
    if (NVSDK_NGX_SUCCEED(NVSDK_NGX_VULKAN_GetFeatureInstanceExtensionRequirements(&discovery.info, &count,
                                                                                    &properties))) {
        for (uint32_t i = 0; properties && i < count; ++i)
            out.append(QByteArray(properties[i].extensionName));
    }
#endif
    return out;
}

QByteArrayList upscalerDeviceExtensions(quint64 instance, quint64 physicalDevice, void *getInstanceProcAddr)
{
    QByteArrayList out;
#if defined(SRPSS_HAS_DLSS)
    Q_UNUSED(getInstanceProcAddr);
    Discovery discovery;
    uint32_t count = 0;
    VkExtensionProperties *properties = nullptr;
    if (NVSDK_NGX_SUCCEED(NVSDK_NGX_VULKAN_GetFeatureDeviceExtensionRequirements(
            reinterpret_cast<VkInstance>(quintptr(instance)), reinterpret_cast<VkPhysicalDevice>(quintptr(physicalDevice)),
            &discovery.info, &count, &properties))) {
        for (uint32_t i = 0; properties && i < count; ++i)
            out.append(QByteArray(properties[i].extensionName));
    }
#else
    Q_UNUSED(instance);
    Q_UNUSED(physicalDevice);
    Q_UNUSED(getInstanceProcAddr);
#endif
    return out;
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
                   ? dlssFacts(vkInstance, vkPhysical, vkDevice, gipa, gdpa, moduleDir)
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
