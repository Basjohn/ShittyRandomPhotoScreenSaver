// The provider list of SRPSS's Linux FFX library (srpss_ffx_compat.h): ffx_provider.h declares GetProvider and
// GetProviderVersions and implements them over a span of providers; each of AMD's signed effect DLLs supplies its own
// list, which the published source does not include. This library provides one effect, the FSR 3.1 upscaler
// (FfxProvider_FSR3Upscale, 3.1.6); the FSR 2 provider the Windows DLL also offers (2.3.4, never selected while a newer
// one is there) is not built.
#include "api/internal/ffx_provider.h"
#include "upscalers/fsr3/include/ffx_provider_fsr3upscale.h"

ffxProvider *GetProvider(ffxStructType_t descType, uint64_t overrideId, void *device,
                         std::optional<ffxProviderExternal> &extProviderSlot)
{
    ffxProvider *const providers[] = { &ffxProvider_FSR3Upscale::GetInstance() };
    return GetProvider(descType, overrideId, device, extProviderSlot, providers);
}

uint64_t GetProviderVersions(ffxStructType_t descType, void *device, uint64_t capacity, uint64_t *versionIds,
                             const char **versionNames, std::optional<ffxProviderExternal> &extProviderSlot)
{
    ffxProvider *const providers[] = { &ffxProvider_FSR3Upscale::GetInstance() };
    return GetProviderVersions(descType, device, capacity, versionIds, versionNames, extProviderSlot, providers);
}
