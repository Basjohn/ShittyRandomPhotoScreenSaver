// The NGX bridge (see ngx_bridge.h): NGX's own types stay in here.
#define SRPSS_NGX_BRIDGE_BUILD 1
#include "ngx_bridge.h"

#include <vulkan/vulkan.h>

#include <nvsdk_ngx_vk.h>
#include <nvsdk_ngx_helpers.h>
#include <nvsdk_ngx_helpers_vk.h>

#include <string.h>

#include <atomic>

namespace {

// NGX's project identity for an application without an NVIDIA-issued id (a custom engine; nvsdk_ngx_defs.h).
const char kProjectId[] = "6f1d2c84-93b7-4e0a-a5c1-3e8b9d27f416";
const char kEngineVersion[] = "1.0";

// NGX's own messages (warnings and errors), the last kMessages kept in memory for the caller's refusal text
// (srpss_ngx_messages); no log file is written. NGX may call from its own threads: each slot is claimed atomically.
constexpr int kMessages = 32;
constexpr int kMessageLength = 400;
char g_messages[kMessages][kMessageLength] = {};
std::atomic<unsigned> g_messageCount { 0 };

// The model a feature is made with, by each quality's name in NGX's messages. NGX says it as the feature is made,
// whatever chose it: "(Quality) Using App hint Preset E", "... App hint Preset A is not available, using title default
// Preset K", or the driver's own setting for this program. Nothing else tells it.
struct Quality
{
    int value;             // NVSDK_NGX_PerfQuality_Value
    const char *said;
    const char *hint;
};
const Quality kQualities[] = {
    { NVSDK_NGX_PerfQuality_Value_MaxPerf, "(Perf)", NVSDK_NGX_Parameter_DLSS_Hint_Render_Preset_Performance },
    { NVSDK_NGX_PerfQuality_Value_Balanced, "(Balanced)", NVSDK_NGX_Parameter_DLSS_Hint_Render_Preset_Balanced },
    { NVSDK_NGX_PerfQuality_Value_MaxQuality, "(Quality)", NVSDK_NGX_Parameter_DLSS_Hint_Render_Preset_Quality },
    { NVSDK_NGX_PerfQuality_Value_UltraPerformance, "(UltraPerf)",
      NVSDK_NGX_Parameter_DLSS_Hint_Render_Preset_UltraPerformance },
    { NVSDK_NGX_PerfQuality_Value_DLAA, "(DLAA)", NVSDK_NGX_Parameter_DLSS_Hint_Render_Preset_DLAA },
};
constexpr int kQualityCount = int(sizeof(kQualities) / sizeof(kQualities[0]));
std::atomic<char> g_ran[kQualityCount] = {};

void keepModel(const char *message)
{
    if (strstr(message, "RayReconstruction"))     // its messages name its own models in the same words
        return;
    const char *last = nullptr;
    for (const char *at = strstr(message, "Preset "); at; at = strstr(at + 1, "Preset "))
        last = at;
    if (!last || last[7] < 'A' || last[7] > 'Z' || (last[8] >= 'a' && last[8] <= 'z'))
        return;
    for (int i = 0; i < kQualityCount; ++i) {
        if (strstr(message, kQualities[i].said))
            g_ran[i].store(char(last[7] - 'A' + 'a'));
    }
}

void NVSDK_CONV keepMessage(const char *message, NVSDK_NGX_Logging_Level, NVSDK_NGX_Feature)
{
    if (!message)
        return;
    keepModel(message);
    const unsigned slot = g_messageCount.fetch_add(1) % unsigned(kMessages);
    strncpy(g_messages[slot], message, kMessageLength - 1);
    g_messages[slot][kMessageLength - 1] = 0;
}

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
        common.LoggingInfo.LoggingCallback = keepMessage;
        // ON: NGX's errors and warnings (P2.3 done, 19 Dec); VERBOSE formatted a message every evaluate.
        common.LoggingInfo.MinimumLoggingLevel = NVSDK_NGX_LOGGING_LEVEL_ON;
        common.LoggingInfo.DisableOtherLoggingSinks = true;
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

// The devices NGX is initialised on (srpss_ngx_init), with their capability parameters; one caller thread at a time.
struct Held
{
    VkDevice device = VK_NULL_HANDLE;
    NVSDK_NGX_Parameter *parameters = nullptr;
};
Held g_held[8];

Held *held(VkDevice device)
{
    for (Held &h : g_held) {
        if (h.device == device && device != VK_NULL_HANDLE)
            return &h;
    }
    return nullptr;
}

NVSDK_NGX_Resource_VK resource(const SrpssNgxImage &image)
{
    VkImageSubresourceRange range = {};
    const VkFormat format = static_cast<VkFormat>(image.format);
    // A depth image is described by its depth aspect (19 Dec: a D32F depth as colour was NGX's invalid parameter).
    const bool depth = format == VK_FORMAT_D32_SFLOAT || format == VK_FORMAT_D16_UNORM
        || format == VK_FORMAT_X8_D24_UNORM_PACK32 || format == VK_FORMAT_D24_UNORM_S8_UINT
        || format == VK_FORMAT_D32_SFLOAT_S8_UINT;
    range.aspectMask = depth ? VK_IMAGE_ASPECT_DEPTH_BIT : VK_IMAGE_ASPECT_COLOR_BIT;
    range.levelCount = 1;
    range.layerCount = 1;
    return NVSDK_NGX_Create_ImageView_Resource_VK(static_cast<VkImageView>(image.view),
                                                  static_cast<VkImage>(image.image), range,
                                                  static_cast<VkFormat>(image.format), image.width, image.height,
                                                  image.read_write != 0);
}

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

SRPSS_NGX_EXPORT int srpss_ngx_requirements(void *instance, void *physicalDevice, const wchar_t *moduleDir,
                                            const wchar_t *dataPath, unsigned *result, unsigned *featureSupported)
{
    if (!result || !featureSupported)
        return 0;
    Discovery discovery(dataPath, moduleDir);
    NVSDK_NGX_FeatureRequirement requirement = {};
    *result = unsigned(NVSDK_NGX_VULKAN_GetFeatureRequirements(static_cast<VkInstance>(instance),
                                                               static_cast<VkPhysicalDevice>(physicalDevice),
                                                               &discovery.info, &requirement));
    *featureSupported = unsigned(requirement.FeatureSupported);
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
    if (held(vkDevice)) {      // srpss_ngx_init holds NGX on this device: report, never shut it down here
        out->requirements_result = out->init_result = out->capability_result = unsigned(NVSDK_NGX_Result_Success);
        NVSDK_NGX_Parameter_GetI(held(vkDevice)->parameters, NVSDK_NGX_Parameter_SuperSampling_Available,
                                 &out->available);
        return 1;
    }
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

SRPSS_NGX_EXPORT int srpss_ngx_init(void *instance, void *physicalDevice, void *device, void *getInstanceProcAddr,
                                    void *getDeviceProcAddr, const wchar_t *moduleDir, const wchar_t *dataPath,
                                    unsigned *result)
{
    const auto vkDevice = static_cast<VkDevice>(device);
    if (held(vkDevice)) {
        if (result)
            *result = unsigned(NVSDK_NGX_Result_Success);
        return 1;
    }
    Held *slot = nullptr;
    for (Held &h : g_held) {
        if (h.device == VK_NULL_HANDLE) {
            slot = &h;
            break;
        }
    }
    if (!slot)
        return 0;
    Discovery discovery(dataPath, moduleDir);
    NVSDK_NGX_Result init = NVSDK_NGX_VULKAN_Init_with_ProjectID(
        kProjectId, NVSDK_NGX_ENGINE_TYPE_CUSTOM, kEngineVersion, dataPath, static_cast<VkInstance>(instance),
        static_cast<VkPhysicalDevice>(physicalDevice), vkDevice,
        reinterpret_cast<PFN_vkGetInstanceProcAddr>(getInstanceProcAddr),
        reinterpret_cast<PFN_vkGetDeviceProcAddr>(getDeviceProcAddr), &discovery.common, NVSDK_NGX_Version_API);
    NVSDK_NGX_Parameter *parameters = nullptr;
    if (NVSDK_NGX_SUCCEED(init))
        init = NVSDK_NGX_VULKAN_GetCapabilityParameters(&parameters);
    if (result)
        *result = unsigned(init);
    if (NVSDK_NGX_FAILED(init) || !parameters) {
        NVSDK_NGX_VULKAN_Shutdown1(vkDevice);
        return 0;
    }
    slot->device = vkDevice;
    slot->parameters = parameters;
    return 1;
}

SRPSS_NGX_EXPORT int srpss_ngx_optimal(void *device, unsigned outWidth, unsigned outHeight, int quality,
                                       SrpssNgxOptimal *out)
{
    Held *h = held(static_cast<VkDevice>(device));
    if (!h || !out)
        return 0;
    memset(out, 0, sizeof(*out));
    out->result = unsigned(NGX_DLSS_GET_OPTIMAL_SETTINGS(
        h->parameters, outWidth, outHeight, static_cast<NVSDK_NGX_PerfQuality_Value>(quality), &out->render_width,
        &out->render_height, &out->max_width, &out->max_height, &out->min_width, &out->min_height, &out->sharpness));
    return NVSDK_NGX_SUCCEED(static_cast<NVSDK_NGX_Result>(out->result)) ? 1 : 0;
}

SRPSS_NGX_EXPORT void *srpss_ngx_create(void *device, void *commandBuffer, unsigned renderWidth,
                                        unsigned renderHeight, unsigned outWidth, unsigned outHeight, int quality,
                                        int flags, int model, char *ran, unsigned *result)
{
    if (ran)
        *ran = 0;
    Held *h = held(static_cast<VkDevice>(device));
    if (!h) {
        if (result)
            *result = unsigned(NVSDK_NGX_Result_FAIL_NotInitialized);
        return nullptr;
    }
    NVSDK_NGX_DLSS_Create_Params create = {};
    create.Feature.InWidth = renderWidth;
    create.Feature.InHeight = renderHeight;
    create.Feature.InTargetWidth = outWidth;
    create.Feature.InTargetHeight = outHeight;
    create.Feature.InPerfQualityValue = static_cast<NVSDK_NGX_PerfQuality_Value>(quality);
    create.InFeatureCreateFlags = flags;
    // The frame's out sits at its allocation's bottom left (a base the evaluate gives): NGX refuses a non-zero output
    // base unless output subrects are enabled here (19 Dec, its verbose log).
    create.InEnableOutputSubrects = true;
    int row = -1;
    for (int i = 0; i < kQualityCount; ++i) {
        if (kQualities[i].value == quality)
            row = i;
    }
    NVSDK_NGX_Handle *feature = nullptr;
    const auto made = [&](int with) {
        if (row >= 0) {
            // The parameters are the device's and stay: said at every create, or the next one would keep this one's.
            NVSDK_NGX_Parameter_SetUI(h->parameters, kQualities[row].hint, unsigned(with));
            g_ran[row].store(0);
        }
        feature = nullptr;
        return NGX_VULKAN_CREATE_DLSS_EXT1(static_cast<VkDevice>(device), static_cast<VkCommandBuffer>(commandBuffer),
                                           1, 1, &feature, h->parameters, &create);
    };
    NVSDK_NGX_Result created = made(model > 0 ? model : NVSDK_NGX_DLSS_Hint_Render_Preset_Default);
    if (NVSDK_NGX_FAILED(created) && model > 0)
        created = made(NVSDK_NGX_DLSS_Hint_Render_Preset_Default);
    if (ran && row >= 0)
        *ran = g_ran[row].load();
    if (result)
        *result = unsigned(created);
    return NVSDK_NGX_SUCCEED(created) ? feature : nullptr;
}

SRPSS_NGX_EXPORT unsigned srpss_ngx_evaluate(void *device, void *commandBuffer, void *feature,
                                             const SrpssNgxImage *color, const SrpssNgxImage *depth,
                                             const SrpssNgxImage *motion, const SrpssNgxImage *output,
                                             unsigned renderWidth, unsigned renderHeight, unsigned inputBaseX,
                                             unsigned inputBaseY, unsigned outputBaseX, unsigned outputBaseY,
                                             float jitterX, float jitterY, float motionScaleX, float motionScaleY,
                                             int reset, float frameTimeMs)
{
    Held *h = held(static_cast<VkDevice>(device));
    if (!h || !feature || !color || !depth || !motion || !output)
        return unsigned(NVSDK_NGX_Result_FAIL_InvalidParameter);
    NVSDK_NGX_Resource_VK inColor = resource(*color);
    NVSDK_NGX_Resource_VK inDepth = resource(*depth);
    NVSDK_NGX_Resource_VK inMotion = resource(*motion);
    NVSDK_NGX_Resource_VK outColor = resource(*output);
    NVSDK_NGX_VK_DLSS_Eval_Params eval = {};
    eval.Feature.pInColor = &inColor;
    eval.Feature.pInOutput = &outColor;
    eval.pInDepth = &inDepth;
    eval.pInMotionVectors = &inMotion;
    eval.InJitterOffsetX = jitterX;
    eval.InJitterOffsetY = jitterY;
    eval.InRenderSubrectDimensions.Width = renderWidth;
    eval.InRenderSubrectDimensions.Height = renderHeight;
    // Version 3: the inputs' content (colour, depth and motion share one layout) and the output's at their bases.
    eval.InColorSubrectBase.X = inputBaseX;
    eval.InColorSubrectBase.Y = inputBaseY;
    eval.InDepthSubrectBase.X = inputBaseX;
    eval.InDepthSubrectBase.Y = inputBaseY;
    eval.InMVSubrectBase.X = inputBaseX;
    eval.InMVSubrectBase.Y = inputBaseY;
    eval.InOutputSubrectBase.X = outputBaseX;
    eval.InOutputSubrectBase.Y = outputBaseY;
    eval.InReset = reset;
    eval.InMVScaleX = motionScaleX;
    eval.InMVScaleY = motionScaleY;
    eval.InFrameTimeDeltaInMsec = frameTimeMs;
    return unsigned(NGX_VULKAN_EVALUATE_DLSS_EXT(static_cast<VkCommandBuffer>(commandBuffer),
                                                 static_cast<NVSDK_NGX_Handle *>(feature), h->parameters, &eval));
}

SRPSS_NGX_EXPORT int srpss_ngx_messages(char *out, int size)
{
    if (!out || size <= 0)
        return 0;
    out[0] = 0;
    const unsigned count = g_messageCount.load();
    const unsigned first = count > unsigned(kMessages) ? count - unsigned(kMessages) : 0;
    int used = 0;
    for (unsigned i = first; i < count && used < size - 1; ++i) {
        const char *m = g_messages[i % unsigned(kMessages)];
        for (int c = 0; m[c] && used < size - 2; ++c)
            out[used++] = m[c];
        if (used < size - 1)
            out[used++] = '\n';
    }
    out[used] = 0;
    return int(count - first);
}

SRPSS_NGX_EXPORT unsigned srpss_ngx_release(void *feature)
{
    return feature ? unsigned(NVSDK_NGX_VULKAN_ReleaseFeature(static_cast<NVSDK_NGX_Handle *>(feature)))
                   : unsigned(NVSDK_NGX_Result_Success);
}

SRPSS_NGX_EXPORT unsigned srpss_ngx_shutdown(void *device)
{
    Held *h = held(static_cast<VkDevice>(device));
    if (!h)
        return unsigned(NVSDK_NGX_Result_Success);
    NVSDK_NGX_VULKAN_DestroyParameters(h->parameters);
    const NVSDK_NGX_Result result = NVSDK_NGX_VULKAN_Shutdown1(h->device);
    h->device = VK_NULL_HANDLE;
    h->parameters = nullptr;
    return unsigned(result);
}

} // extern "C"
