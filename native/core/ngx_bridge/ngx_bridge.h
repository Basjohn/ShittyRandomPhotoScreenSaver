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

#define SRPSS_NGX_BRIDGE_VERSION 1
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

typedef int (*SrpssNgxBridgeVersionFn)(void);
typedef int (*SrpssNgxInstanceExtensionsFn)(const wchar_t *dataPath, SrpssNgxNames *out);
typedef int (*SrpssNgxDeviceExtensionsFn)(void *instance, void *physicalDevice, const wchar_t *dataPath,
                                          SrpssNgxNames *out);
typedef int (*SrpssNgxFactsFn)(void *instance, void *physicalDevice, void *device, void *getInstanceProcAddr,
                               void *getDeviceProcAddr, const wchar_t *moduleDir, const wchar_t *dataPath,
                               SrpssNgxFacts *out);

SRPSS_NGX_EXPORT int srpss_ngx_bridge_version(void);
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

#ifdef __cplusplus
}
#endif

#endif /* SRPSS_NGX_BRIDGE_H */
