// The Linux FFX library's smoke (scripts/linux/ffx_loader_smoke.sh; no window): dlopen libamd_fidelityfx_loader_vk.so
// as the core does (src/upscalers.cpp), ask ffxQuery for the Vulkan upscaler versions on a device of this machine, then
// create and destroy an FSR upscale context with the core's flags (which builds every FSR pass's pipeline from the
// generated SPIR-V). Prints one line a step; exits non-zero at the first failure.
#include <dlfcn.h>
#include <vulkan/vulkan.h>

#define __declspec(x)
#include <ffx_api.h>
#include <vk/ffx_api_vk.h>
#include <ffx_upscale.h>
#undef __declspec

#include <chrono>
#include <cstdio>
#include <cstring>
#include <vector>

namespace {

double msSince(std::chrono::steady_clock::time_point start)
{
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count();
}

int fail(const char *what, long code)
{
    std::printf("FAIL %s (%ld)\n", what, code);
    return 1;
}

// The device's entry points as the FFX backend reaches them (VkDeviceContext's vkGetDeviceProcAddr): each call that
// returns a VkResult is checked here, so a refusal names the Vulkan call and whether it is the device's or ours.
int g_pipelines = 0;
#define SRPSS_TRACE(name, params, args, detail)                                                                       \
    PFN_##name real_##name = nullptr;                                                                                \
    VKAPI_ATTR VkResult VKAPI_CALL trace_##name params                                                               \
    {                                                                                                                \
        const VkResult r = real_##name args;                                                                         \
        if (r != VK_SUCCESS) {                                                                                       \
            std::printf("vulkan: %s returned %d", #name, int(r));                                                    \
            detail;                                                                                                  \
            std::printf("\n");                                                                                       \
        }                                                                                                            \
        return r;                                                                                                    \
    }
SRPSS_TRACE(vkCreateImage, (VkDevice d, const VkImageCreateInfo *i, const VkAllocationCallbacks *a, VkImage *o),
            (d, i, a, o), std::printf(" (format %d, usage 0x%x, %ux%u, mips %u)", int(i->format), i->usage,
                                      i->extent.width, i->extent.height, i->mipLevels))
SRPSS_TRACE(vkCreateImageView, (VkDevice d, const VkImageViewCreateInfo *i, const VkAllocationCallbacks *a,
                                VkImageView *o), (d, i, a, o), std::printf(" (format %d)", int(i->format)))
SRPSS_TRACE(vkCreateBuffer, (VkDevice d, const VkBufferCreateInfo *i, const VkAllocationCallbacks *a, VkBuffer *o),
            (d, i, a, o), std::printf(" (size %llu, usage 0x%x)", (unsigned long long)i->size, i->usage))
SRPSS_TRACE(vkCreateBufferView, (VkDevice d, const VkBufferViewCreateInfo *i, const VkAllocationCallbacks *a,
                                 VkBufferView *o), (d, i, a, o), std::printf(" (format %d)", int(i->format)))
SRPSS_TRACE(vkAllocateMemory, (VkDevice d, const VkMemoryAllocateInfo *i, const VkAllocationCallbacks *a,
                               VkDeviceMemory *o), (d, i, a, o),
            std::printf(" (size %llu, type %u)", (unsigned long long)i->allocationSize, i->memoryTypeIndex))
SRPSS_TRACE(vkBindImageMemory, (VkDevice d, VkImage i, VkDeviceMemory m, VkDeviceSize o), (d, i, m, o), (void)0)
SRPSS_TRACE(vkBindBufferMemory, (VkDevice d, VkBuffer b, VkDeviceMemory m, VkDeviceSize o), (d, b, m, o), (void)0)
SRPSS_TRACE(vkMapMemory, (VkDevice d, VkDeviceMemory m, VkDeviceSize o, VkDeviceSize s, VkMemoryMapFlags f, void **p),
            (d, m, o, s, f, p), (void)0)
SRPSS_TRACE(vkCreateSampler, (VkDevice d, const VkSamplerCreateInfo *i, const VkAllocationCallbacks *a, VkSampler *o),
            (d, i, a, o), (void)0)
SRPSS_TRACE(vkCreateDescriptorPool, (VkDevice d, const VkDescriptorPoolCreateInfo *i,
                                     const VkAllocationCallbacks *a, VkDescriptorPool *o), (d, i, a, o),
            std::printf(" (max sets %u, pool sizes %u)", i->maxSets, i->poolSizeCount))
SRPSS_TRACE(vkAllocateDescriptorSets, (VkDevice d, const VkDescriptorSetAllocateInfo *i, VkDescriptorSet *o),
            (d, i, o), (void)0)
SRPSS_TRACE(vkCreateDescriptorSetLayout, (VkDevice d, const VkDescriptorSetLayoutCreateInfo *i,
                                          const VkAllocationCallbacks *a, VkDescriptorSetLayout *o), (d, i, a, o),
            std::printf(" (%u bindings)", i->bindingCount))
SRPSS_TRACE(vkCreatePipelineLayout, (VkDevice d, const VkPipelineLayoutCreateInfo *i, const VkAllocationCallbacks *a,
                                     VkPipelineLayout *o), (d, i, a, o), (void)0)
SRPSS_TRACE(vkCreateShaderModule, (VkDevice d, const VkShaderModuleCreateInfo *i, const VkAllocationCallbacks *a,
                                   VkShaderModule *o), (d, i, a, o),
            std::printf(" (%zu bytes)", size_t(i->codeSize)))
VKAPI_ATTR VkResult VKAPI_CALL traceCreateComputePipelines(VkDevice d, VkPipelineCache c, uint32_t n,
                                                           const VkComputePipelineCreateInfo *i,
                                                           const VkAllocationCallbacks *a, VkPipeline *o);
PFN_vkCreateComputePipelines real_vkCreateComputePipelines = nullptr;
VKAPI_ATTR VkResult VKAPI_CALL traceCreateComputePipelines(VkDevice d, VkPipelineCache c, uint32_t n,
                                                           const VkComputePipelineCreateInfo *i,
                                                           const VkAllocationCallbacks *a, VkPipeline *o)
{
    const VkResult r = real_vkCreateComputePipelines(d, c, n, i, a, o);
    if (r == VK_SUCCESS)
        g_pipelines += int(n);
    else
        std::printf("vulkan: vkCreateComputePipelines returned %d (pipeline %d, entry %s)\n", int(r), g_pipelines + 1,
                    i->stage.pName);
    return r;
}

PFN_vkGetDeviceProcAddr g_realGdpa = nullptr;
VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL tracingGdpa(VkDevice device, const char *name)
{
    const PFN_vkVoidFunction real = g_realGdpa(device, name);
#define SRPSS_HOOK(fn, hook)                                                                                         \
    if (real && std::strcmp(name, #fn) == 0) {                                                                       \
        real_##fn = reinterpret_cast<PFN_##fn>(real);                                                                \
        return reinterpret_cast<PFN_vkVoidFunction>(hook);                                                           \
    }
    SRPSS_HOOK(vkCreateImage, trace_vkCreateImage)
    SRPSS_HOOK(vkCreateImageView, trace_vkCreateImageView)
    SRPSS_HOOK(vkCreateBuffer, trace_vkCreateBuffer)
    SRPSS_HOOK(vkCreateBufferView, trace_vkCreateBufferView)
    SRPSS_HOOK(vkAllocateMemory, trace_vkAllocateMemory)
    SRPSS_HOOK(vkBindImageMemory, trace_vkBindImageMemory)
    SRPSS_HOOK(vkBindBufferMemory, trace_vkBindBufferMemory)
    SRPSS_HOOK(vkMapMemory, trace_vkMapMemory)
    SRPSS_HOOK(vkCreateSampler, trace_vkCreateSampler)
    SRPSS_HOOK(vkCreateDescriptorPool, trace_vkCreateDescriptorPool)
    SRPSS_HOOK(vkAllocateDescriptorSets, trace_vkAllocateDescriptorSets)
    SRPSS_HOOK(vkCreateDescriptorSetLayout, trace_vkCreateDescriptorSetLayout)
    SRPSS_HOOK(vkCreatePipelineLayout, trace_vkCreatePipelineLayout)
    SRPSS_HOOK(vkCreateShaderModule, trace_vkCreateShaderModule)
    SRPSS_HOOK(vkCreateComputePipelines, traceCreateComputePipelines)
#undef SRPSS_HOOK
    return real;
}

} // namespace

int main(int argc, char **argv)
{
    if (argc < 2)
        return fail("usage: ffx_loader_smoke <libamd_fidelityfx_loader_vk.so>", 2);
    auto start = std::chrono::steady_clock::now();
    void *library = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!library) {
        std::printf("FAIL dlopen: %s\n", dlerror());
        return 1;
    }
    const auto create = reinterpret_cast<PfnFfxCreateContext>(dlsym(library, "ffxCreateContext"));
    const auto destroy = reinterpret_cast<PfnFfxDestroyContext>(dlsym(library, "ffxDestroyContext"));
    const auto configure = reinterpret_cast<PfnFfxConfigure>(dlsym(library, "ffxConfigure"));
    const auto query = reinterpret_cast<PfnFfxQuery>(dlsym(library, "ffxQuery"));
    const auto dispatch = reinterpret_cast<PfnFfxDispatch>(dlsym(library, "ffxDispatch"));
    if (!create || !destroy || !configure || !query || !dispatch)
        return fail("an FFX entry point is missing", 0);
    std::printf("dlopen ok: five FFX entry points (%.1f ms)\n", msSince(start));

    VkApplicationInfo app = { VK_STRUCTURE_TYPE_APPLICATION_INFO };
    app.pApplicationName = "srpss-ffx-smoke";
    app.apiVersion = VK_API_VERSION_1_2;
    VkInstanceCreateInfo instanceInfo = { VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO };
    instanceInfo.pApplicationInfo = &app;
    VkInstance instance = VK_NULL_HANDLE;
    if (VkResult r = vkCreateInstance(&instanceInfo, nullptr, &instance); r != VK_SUCCESS)
        return fail("vkCreateInstance", r);
    uint32_t count = 0;
    vkEnumeratePhysicalDevices(instance, &count, nullptr);
    std::vector<VkPhysicalDevice> physicals(count);
    vkEnumeratePhysicalDevices(instance, &count, physicals.data());
    if (physicals.empty())
        return fail("no Vulkan physical device", 0);
    VkPhysicalDevice physical = physicals[0];
    for (VkPhysicalDevice candidate : physicals) {
        VkPhysicalDeviceProperties p;
        vkGetPhysicalDeviceProperties(candidate, &p);
        if (p.deviceType == VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU) {
            physical = candidate;
            break;
        }
    }
    VkPhysicalDeviceProperties properties;
    vkGetPhysicalDeviceProperties(physical, &properties);
    std::printf("device: %s (Vulkan %u.%u.%u, driver 0x%x)\n", properties.deviceName,
                VK_API_VERSION_MAJOR(properties.apiVersion), VK_API_VERSION_MINOR(properties.apiVersion),
                VK_API_VERSION_PATCH(properties.apiVersion), properties.driverVersion);

    // The features FSR's SPIR-V may use, enabled where offered (as Qt enables the supported ones for the core).
    VkPhysicalDeviceVulkan12Features features12 = { VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES };
    VkPhysicalDeviceVulkan11Features features11 = { VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_1_FEATURES };
    features11.pNext = &features12;
    VkPhysicalDeviceFeatures2 features = { VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2 };
    features.pNext = &features11;
    vkGetPhysicalDeviceFeatures2(physical, &features);
    features.features.robustBufferAccess = VK_FALSE;
    std::printf("features: shaderFloat16 %u, storageBuffer16BitAccess %u, storageImageWriteWithoutFormat %u, "
                "storageImageReadWithoutFormat %u\n",
                features12.shaderFloat16, features11.storageBuffer16BitAccess,
                features.features.shaderStorageImageWriteWithoutFormat,
                features.features.shaderStorageImageReadWithoutFormat);

    uint32_t families = 0;
    vkGetPhysicalDeviceQueueFamilyProperties(physical, &families, nullptr);
    std::vector<VkQueueFamilyProperties> familyProperties(families);
    vkGetPhysicalDeviceQueueFamilyProperties(physical, &families, familyProperties.data());
    uint32_t family = 0;
    while (family < families && !(familyProperties[family].queueFlags & VK_QUEUE_COMPUTE_BIT))
        ++family;
    if (family == families)
        return fail("no compute queue family", 0);
    const float priority = 1.0f;
    VkDeviceQueueCreateInfo queueInfo = { VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO };
    queueInfo.queueFamilyIndex = family;
    queueInfo.queueCount = 1;
    queueInfo.pQueuePriorities = &priority;
    VkDeviceCreateInfo deviceInfo = { VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO };
    deviceInfo.pNext = &features;
    deviceInfo.queueCreateInfoCount = 1;
    deviceInfo.pQueueCreateInfos = &queueInfo;
    VkDevice device = VK_NULL_HANDLE;
    if (VkResult r = vkCreateDevice(physical, &deviceInfo, nullptr, &device); r != VK_SUCCESS)
        return fail("vkCreateDevice", r);

    g_realGdpa = vkGetDeviceProcAddr;
    VkDeviceContext context = { device, physical, tracingGdpa };
    ffxQueryDescGetVersions versions = {};
    versions.header.type = FFX_API_QUERY_DESC_TYPE_GET_VERSIONS;
    versions.createDescType = FFX_API_CREATE_CONTEXT_DESC_TYPE_UPSCALE;
    versions.device = &context;
    uint64_t versionCount = 0;
    versions.outputCount = &versionCount;
    ffxReturnCode_t result = query(nullptr, &versions.header);
    if (result != FFX_API_RETURN_OK || versionCount == 0)
        return fail("ffxQuery GET_VERSIONS (count)", long(result));
    std::vector<uint64_t> ids(versionCount);
    std::vector<const char *> names(versionCount);
    versions.versionIds = ids.data();
    versions.versionNames = names.data();
    result = query(nullptr, &versions.header);
    if (result != FFX_API_RETURN_OK)
        return fail("ffxQuery GET_VERSIONS", long(result));
    for (uint64_t i = 0; i < versionCount; ++i)
        std::printf("ffxQuery GET_VERSIONS: id 0x%llx name %s\n", static_cast<unsigned long long>(ids[i]),
                    names[i] ? names[i] : "?");

    ffxCreateBackendVKDesc backend = {};
    backend.header.type = FFX_API_CREATE_CONTEXT_DESC_TYPE_BACKEND_VK;
    backend.deviceContext = context;
    ffxCreateContextDescUpscale upscale = {};
    upscale.header.type = FFX_API_CREATE_CONTEXT_DESC_TYPE_UPSCALE;
    upscale.header.pNext = &backend.header;
    upscale.flags = FFX_UPSCALE_ENABLE_HIGH_DYNAMIC_RANGE | FFX_UPSCALE_ENABLE_AUTO_EXPOSURE;   // the core's
    upscale.maxRenderSize = { 2560, 1440 };
    upscale.maxUpscaleSize = { 3840, 2160 };
    ffxContext upscaler = nullptr;
    start = std::chrono::steady_clock::now();
    result = create(&upscaler, &upscale.header, nullptr);
    if (result != FFX_API_RETURN_OK || !upscaler) {
        std::printf("compute pipelines made before the refusal: %d\n", g_pipelines);
        return fail("ffxCreateContext (FSR upscale, 2560x1440 to 3840x2160)", long(result));
    }
    std::printf("ffxCreateContext: FSR upscale context made, 2560x1440 to 3840x2160, %d compute pipelines (%.1f ms)\n",
                g_pipelines, msSince(start));

    ffxQueryDescUpscaleGetRenderResolutionFromQualityMode render = {};
    render.header.type = FFX_API_QUERY_DESC_TYPE_UPSCALE_GETRENDERRESOLUTIONFROMQUALITYMODE;
    render.displayWidth = 3840;
    render.displayHeight = 2160;
    render.qualityMode = FFX_UPSCALE_QUALITY_MODE_QUALITY;
    uint32_t renderWidth = 0, renderHeight = 0;
    render.pOutRenderWidth = &renderWidth;
    render.pOutRenderHeight = &renderHeight;
    result = query(&upscaler, &render.header);
    std::printf("ffxQuery render size at Quality for 3840x2160: %ux%u (result %d)\n", renderWidth, renderHeight,
                int(result));

    result = destroy(&upscaler, nullptr);
    if (result != FFX_API_RETURN_OK)
        return fail("ffxDestroyContext", long(result));
    std::printf("ffxDestroyContext: ok\n");
    vkDestroyDevice(device, nullptr);
    vkDestroyInstance(instance, nullptr);
    dlclose(library);
    std::printf("PASS\n");
    return 0;
}
