/* The NGX bridge (19 Dec 2026; Docs/Guides/Upscalers_DLSS_FSR.md): NVIDIA's NGX (DLSS) behind a plain C interface in
 * its own shared library, srpss_ngx. NGX's Windows libraries use the C++ standard library; the core imports nothing
 * from msvcp140.dll (the process's copy is shiboken6's, older than the compiler: the import check refuses it), so the
 * bridge links NGX's static-runtime library (nvsdk_ngx_s.lib) with the static runtime (/MT) and imports no C++
 * runtime DLL at all. The core loads it at runtime from its own folder (upscalers.cpp); absent, DLSS is unavailable.
 * Nothing but C types crosses this interface; every string NGX needs is a platform wchar_t path the caller owns. */
#ifndef SRPSS_NGX_BRIDGE_H
#define SRPSS_NGX_BRIDGE_H

#include <wchar.h>

#ifdef __cplusplus
extern "C" {
#endif

#if defined(_WIN32)
#  if defined(SRPSS_NGX_BRIDGE_BUILD)
#    define SRPSS_NGX_EXPORT __declspec(dllexport)
#  else
#    define SRPSS_NGX_EXPORT __declspec(dllimport)
#  endif
#else
#  define SRPSS_NGX_EXPORT __attribute__((visibility("default")))
#endif

#define SRPSS_NGX_BRIDGE_VERSION 5
#define SRPSS_NGX_MAX_NAMES 32
#define SRPSS_NGX_NAME_LENGTH 256

typedef struct SrpssNgxNames
{
    int count;
    char names[SRPSS_NGX_MAX_NAMES][SRPSS_NGX_NAME_LENGTH];
} SrpssNgxNames;

typedef struct SrpssNgxFacts
{
    unsigned requirements_result;   /* NVSDK_NGX_VULKAN_GetFeatureRequirements */
    unsigned feature_supported_bits;
    unsigned init_result;           /* NVSDK_NGX_VULKAN_Init_with_ProjectID */
    unsigned capability_result;     /* NVSDK_NGX_VULKAN_GetCapabilityParameters */
    int available;                  /* SuperSampling.Available */
    int needs_updated_driver;
    int min_driver_major;
    int min_driver_minor;
    unsigned feature_init_result;
} SrpssNgxFacts;

/* An image NGX reads or writes: inputs in VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL (sampled), the output in
 * VK_IMAGE_LAYOUT_GENERAL (storage), as the DLSS programming guide's resource states (3.4); DLSS returns them so. */
typedef struct SrpssNgxImage
{
    void *image;          /* VkImage */
    void *view;           /* VkImageView */
    unsigned format;      /* VkFormat */
    unsigned width;
    unsigned height;
    int read_write;
} SrpssNgxImage;

typedef struct SrpssNgxOptimal
{
    unsigned result;      /* NGX_DLSS_GET_OPTIMAL_SETTINGS */
    unsigned render_width;
    unsigned render_height;
    unsigned min_width;
    unsigned min_height;
    unsigned max_width;
    unsigned max_height;
    float sharpness;
} SrpssNgxOptimal;

typedef int (*SrpssNgxBridgeVersionFn)(void);
typedef int (*SrpssNgxInitFn)(void *instance, void *physicalDevice, void *device, void *getInstanceProcAddr,
                              void *getDeviceProcAddr, const wchar_t *moduleDir, const wchar_t *dataPath,
                              unsigned *result);
typedef int (*SrpssNgxOptimalFn)(void *device, unsigned outWidth, unsigned outHeight, int quality,
                                 SrpssNgxOptimal *out);
typedef void *(*SrpssNgxCreateFn)(void *device, void *commandBuffer, unsigned renderWidth, unsigned renderHeight,
                                  unsigned outWidth, unsigned outHeight, int quality, int flags, int model,
                                  char *ran, unsigned *result);
typedef unsigned (*SrpssNgxEvaluateFn)(void *device, void *commandBuffer, void *feature, const SrpssNgxImage *color,
                                       const SrpssNgxImage *depth, const SrpssNgxImage *motion,
                                       const SrpssNgxImage *output, unsigned renderWidth, unsigned renderHeight,
                                       unsigned inputBaseX, unsigned inputBaseY, unsigned outputBaseX,
                                       unsigned outputBaseY, float jitterX, float jitterY, float motionScaleX,
                                       float motionScaleY, int reset, float frameTimeMs);
typedef unsigned (*SrpssNgxReleaseFn)(void *feature);
typedef int (*SrpssNgxMessagesFn)(char *out, int size);
typedef unsigned (*SrpssNgxShutdownFn)(void *device);
typedef int (*SrpssNgxInstanceExtensionsFn)(const wchar_t *dataPath, SrpssNgxNames *out);
typedef int (*SrpssNgxDeviceExtensionsFn)(void *instance, void *physicalDevice, const wchar_t *dataPath,
                                          SrpssNgxNames *out);
/* Version 4 (ABI 76): DLSS's requirements on (instance, physical device) alone, no initialisation: the NGX result and
   NVSDK_NGX_FeatureRequirement's FeatureSupported (0: supported). Returns 1 when NGX answered. */
typedef int (*SrpssNgxRequirementsFn)(void *instance, void *physicalDevice, const wchar_t *moduleDir,
                                      const wchar_t *dataPath, unsigned *result, unsigned *featureSupported);
typedef int (*SrpssNgxFactsFn)(void *instance, void *physicalDevice, void *device, void *getInstanceProcAddr,
                               void *getDeviceProcAddr, const wchar_t *moduleDir, const wchar_t *dataPath,
                               SrpssNgxFacts *out);

SRPSS_NGX_EXPORT int srpss_ngx_bridge_version(void);
SRPSS_NGX_EXPORT int srpss_ngx_requirements(void *instance, void *physicalDevice, const wchar_t *moduleDir,
                                            const wchar_t *dataPath, unsigned *result, unsigned *featureSupported);
/* The instance extensions NGX asks for (before the instance exists). Returns 1 when NGX answered. */
SRPSS_NGX_EXPORT int srpss_ngx_instance_extensions(const wchar_t *dataPath, SrpssNgxNames *out);
/* The device extensions NGX asks for on (instance, physical device), before the device exists. */
SRPSS_NGX_EXPORT int srpss_ngx_device_extensions(void *instance, void *physicalDevice, const wchar_t *dataPath,
                                                 SrpssNgxNames *out);
/* NGX initialised on the device, Super Resolution's capability read, NGX shut down on the device again. Returns 1
 * when the query ran (whatever it found). */
SRPSS_NGX_EXPORT int srpss_ngx_facts(void *instance, void *physicalDevice, void *device, void *getInstanceProcAddr,
                                     void *getDeviceProcAddr, const wchar_t *moduleDir, const wchar_t *dataPath,
                                     SrpssNgxFacts *out);

/* Version 2 (19 Dec): DLSS Super Resolution itself. NGX initialised on a device and held, its capability parameters
 * kept, until srpss_ngx_shutdown(device) (one thread at a time: the caller's). quality is NVSDK_NGX_PerfQuality_Value
 * (0 Performance, 1 Balanced, 2 Quality, 3 Ultra Performance, 5 DLAA); flags NVSDK_NGX_DLSS_Feature_Flags. The
 * feature is created and evaluated into the caller's command buffer; results are NVSDK_NGX_Result (1: success).
 * Version 3 (19 Dec, the frame's evaluate): the evaluate takes the subrects' bases, the inputs' (colour, depth and motion
 * in one layout) and the output's, in pixels from each image's first row.
 * Version 5 (ABI 97): the create takes the model, NVSDK_NGX_DLSS_Hint_Render_Preset's number (0: the library's own
 * choice), and answers in `ran` the letter of the one the library says it made the feature with (0: it did not say).
 * A model the library does not have, or refuses, draws with its own choice: the create fails for no model's sake. */
SRPSS_NGX_EXPORT int srpss_ngx_init(void *instance, void *physicalDevice, void *device, void *getInstanceProcAddr,
                                    void *getDeviceProcAddr, const wchar_t *moduleDir, const wchar_t *dataPath,
                                    unsigned *result);
SRPSS_NGX_EXPORT int srpss_ngx_optimal(void *device, unsigned outWidth, unsigned outHeight, int quality,
                                       SrpssNgxOptimal *out);
SRPSS_NGX_EXPORT void *srpss_ngx_create(void *device, void *commandBuffer, unsigned renderWidth,
                                        unsigned renderHeight, unsigned outWidth, unsigned outHeight, int quality,
                                        int flags, int model, char *ran, unsigned *result);
SRPSS_NGX_EXPORT unsigned srpss_ngx_evaluate(void *device, void *commandBuffer, void *feature,
                                             const SrpssNgxImage *color, const SrpssNgxImage *depth,
                                             const SrpssNgxImage *motion, const SrpssNgxImage *output,
                                             unsigned renderWidth, unsigned renderHeight, unsigned inputBaseX,
                                             unsigned inputBaseY, unsigned outputBaseX, unsigned outputBaseY,
                                             float jitterX, float jitterY, float motionScaleX, float motionScaleY,
                                             int reset, float frameTimeMs);
SRPSS_NGX_EXPORT unsigned srpss_ngx_release(void *feature);
/* Version 3: NGX's last messages (warnings and errors, at most 32, newest last), one a line, into `out`; how many. */
SRPSS_NGX_EXPORT int srpss_ngx_messages(char *out, int size);
SRPSS_NGX_EXPORT unsigned srpss_ngx_shutdown(void *device);

#ifdef __cplusplus
}
#endif

#endif /* SRPSS_NGX_BRIDGE_H */
