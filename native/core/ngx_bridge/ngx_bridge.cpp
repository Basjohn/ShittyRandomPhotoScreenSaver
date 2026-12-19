// The NGX bridge (see ngx_bridge.h): NGX's own types stay in here.
#define SRPSS_NGX_BRIDGE_BUILD 1
#include "ngx_bridge.h"

#include <vulkan/vulkan.h>

#include <nvsdk_ngx_vk.h>
#include <nvsdk_ngx_helpers_vk.h>

#include <string.h>

namespace {

// NGX's project identity for an application without an NVIDIA-issued id (a custom engine; nvsdk_ngx_defs.h).
const char kProjectId[] = "6f1d2c84-93b7-4e0a-a5c1-3e8b9d27f416";
const char kEngineVersion[] = "1.0";

struct Discovery
{
    const wchar_t *paths[1] = { nullptr };
    NVSDK_NGX_FeatureCommonInfo common = {};
    NVSDK_NGX_FeatureDiscoveryInfo info = {};

    Discovery(const wchar_t *dataPath, const wchar_t *moduleDir)
    {
        if (moduleDir && moduleDir[0]) {       // NGX looks for nvngx_dlss there as well as beside the executable
            paths[0] = moduleDir;
            common.PathListInfo.Path = paths;
            common.PathListInfo.Length = 1;
        }
        info.SDKVersion = NVSDK_NGX_Version_API;
        info.FeatureID = NVSDK_NGX_Feature_SuperSampling;
        info.Identifier.IdentifierType = NVSDK_NGX_Application_Identifier_Type_Project_Id;
        info.Identifier.v.ProjectDesc.ProjectId = kProjectId;
        info.Identifier.v.ProjectDesc.EngineType = NVSDK_NGX_ENGINE_TYPE_CUSTOM;
        info.Identifier.v.ProjectDesc.EngineVersion = kEngineVersion;
        info.ApplicationDataPath = dataPath;
        info.FeatureInfo = &common;
    }
};

void copyNames(uint32_t count, const VkExtensionProperties *properties, SrpssNgxNames *out)
{
    out->count = 0;
    for (uint32_t i = 0; properties && i < count && out->count < SRPSS_NGX_MAX_NAMES; ++i) {
        strncpy(out->names[out->count], properties[i].extensionName, SRPSS_NGX_NAME_LENGTH - 1);
        out->names[out->count][SRPSS_NGX_NAME_LENGTH - 1] = 0;
        ++out->count;
    }
}

} // namespace

extern "C" {

SRPSS_NGX_EXPORT int srpss_ngx_bridge_version(void)
{
    return SRPSS_NGX_BRIDGE_VERSION;
}

SRPSS_NGX_EXPORT int srpss_ngx_instance_extensions(const wchar_t *dataPath, SrpssNgxNames *out)
{
    if (!out)
        return 0;
    out->count = 0;
    Discovery discovery(dataPath, nullptr);
    uint32_t count = 0;
    VkExtensionProperties *properties = nullptr;
    if (NVSDK_NGX_FAILED(NVSDK_NGX_VULKAN_GetFeatureInstanceExtensionRequirements(&discovery.info, &count,
                                                                                   &properties)))
        return 0;
    copyNames(count, properties, out);
    return 1;
}

SRPSS_NGX_EXPORT int srpss_ngx_device_extensions(void *instance, void *physicalDevice, const wchar_t *dataPath,
                                                 SrpssNgxNames *out)
{
    if (!out)
        return 0;
    out->count = 0;
    Discovery discovery(dataPath, nullptr);
    uint32_t count = 0;
    VkExtensionProperties *properties = nullptr;
    if (NVSDK_NGX_FAILED(NVSDK_NGX_VULKAN_GetFeatureDeviceExtensionRequirements(
            static_cast<VkInstance>(instance), static_cast<VkPhysicalDevice>(physicalDevice), &discovery.info, &count,
            &properties)))
        return 0;
    copyNames(count, properties, out);
    return 1;
}

SRPSS_NGX_EXPORT int srpss_ngx_facts(void *instance, void *physicalDevice, void *device, void *getInstanceProcAddr,
                                     void *getDeviceProcAddr, const wchar_t *moduleDir, const wchar_t *dataPath,
                                     SrpssNgxFacts *out)
{
    if (!out)
        return 0;
    memset(out, 0, sizeof(*out));
    const auto vkInstance = static_cast<VkInstance>(instance);
    const auto vkPhysical = static_cast<VkPhysicalDevice>(physicalDevice);
    const auto vkDevice = static_cast<VkDevice>(device);
    Discovery discovery(dataPath, moduleDir);
    NVSDK_NGX_FeatureRequirement requirement = {};
    out->requirements_result = unsigned(NVSDK_NGX_VULKAN_GetFeatureRequirements(vkInstance, vkPhysical,
                                                                                &discovery.info, &requirement));
    out->feature_supported_bits = unsigned(requirement.FeatureSupported);
    const NVSDK_NGX_Result init = NVSDK_NGX_VULKAN_Init_with_ProjectID(
        kProjectId, NVSDK_NGX_ENGINE_TYPE_CUSTOM, kEngineVersion, dataPath, vkInstance, vkPhysical, vkDevice,
        reinterpret_cast<PFN_vkGetInstanceProcAddr>(getInstanceProcAddr),
        reinterpret_cast<PFN_vkGetDeviceProcAddr>(getDeviceProcAddr), &discovery.common, NVSDK_NGX_Version_API);
    out->init_result = unsigned(init);
    if (NVSDK_NGX_FAILED(init))
        return 1;
    NVSDK_NGX_Parameter *parameters = nullptr;
    const NVSDK_NGX_Result got = NVSDK_NGX_VULKAN_GetCapabilityParameters(&parameters);
    out->capability_result = unsigned(got);
    if (NVSDK_NGX_SUCCEED(got) && parameters) {
        int initResult = 0;
        NVSDK_NGX_Parameter_GetI(parameters, NVSDK_NGX_Parameter_SuperSampling_Available, &out->available);
        NVSDK_NGX_Parameter_GetI(parameters, NVSDK_NGX_Parameter_SuperSampling_NeedsUpdatedDriver,
                                 &out->needs_updated_driver);
        NVSDK_NGX_Parameter_GetI(parameters, NVSDK_NGX_Parameter_SuperSampling_MinDriverVersionMajor,
                                 &out->min_driver_major);
        NVSDK_NGX_Parameter_GetI(parameters, NVSDK_NGX_Parameter_SuperSampling_MinDriverVersionMinor,
                                 &out->min_driver_minor);
        NVSDK_NGX_Parameter_GetI(parameters, NVSDK_NGX_Parameter_SuperSampling_FeatureInitResult, &initResult);
        out->feature_init_result = unsigned(initResult);
        NVSDK_NGX_VULKAN_DestroyParameters(parameters);
    }
    NVSDK_NGX_VULKAN_Shutdown1(vkDevice);
    return 1;
}

} // extern "C"
