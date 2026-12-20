// The Linux build of AMD's FFX API and FSR 3.1 upscaler (Upscalers_DLSS_FSR.md, "Linux: FSR built from AMD's source";
// Docs/Guides/Upscalers_DLSS_FSR.md), force-included into every source of libamd_fidelityfx_loader_vk.so so AMD's
// pinned v2.4.0 sources compile unmodified with GCC:
// 1. the MSVC runtime's bounds-checked string functions and macros the sources call (wcscpy_s, _countof, ...);
// 2. __declspec(dllexport) as GCC's default visibility (the library builds with -fvisibility=hidden, so the five FFX
//    entry points are its only exports);
// 3. ffxProviderExternal, which ffx_provider.h and ffx_api.cpp name but the published source does not define: AMD's
//    driver-side provider (an upgraded FSR that AMD's Windows driver may offer, loaded by the signed DLLs). Linux has
//    none, so the slot is a provider that is never valid; FFX_BACKEND_VK stays undefined, so the API never tries to
//    fill it. The type must be complete where ffx_provider.h's inline functions use it, after ffxProvider is defined
//    there, so it is a class template over its base (instantiated only at that use).
#pragma once

#include <alloca.h>
#include <math.h>
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

#define __declspec(x) __attribute__((visibility("default")))

#ifndef _TRUNCATE
#define _TRUNCATE ((size_t)-1)
#endif
#define _countof(array) (sizeof(array) / sizeof((array)[0]))
#define swprintf_s swprintf
#define sprintf_s snprintf
#define UNREFERENCED_PARAMETER(x) ((void)(x))
// ffx_util.h's own definition, for ffx_message.cpp, which uses it outside Windows without including ffx_util.h.
#define FFX_UNUSED(x) ((void)(x))

#ifdef __cplusplus
#include <locale>   // std::wstring_convert (ffx_vk.cpp's non-Windows UTF-8 conversion; <codecvt> alone lacks it)
// The MSVC contracts: copy src whole or fail with an empty destination (EINVAL 22, ERANGE 34); strncpy_s with
// _TRUNCATE copies what fits and terminates.
inline int wcscpy_s(wchar_t *dst, size_t size, const wchar_t *src)
{
    if (!dst || !size)
        return 22;
    if (!src) {
        dst[0] = 0;
        return 22;
    }
    const size_t length = wcslen(src);
    if (length >= size) {
        dst[0] = 0;
        return 34;
    }
    wmemcpy(dst, src, length + 1);
    return 0;
}
template <size_t N>
inline int wcscpy_s(wchar_t (&dst)[N], const wchar_t *src)
{
    return wcscpy_s(dst, N, src);
}
inline int strcpy_s(char *dst, size_t size, const char *src)
{
    if (!dst || !size)
        return 22;
    if (!src) {
        dst[0] = 0;
        return 22;
    }
    const size_t length = strlen(src);
    if (length >= size) {
        dst[0] = 0;
        return 34;
    }
    memcpy(dst, src, length + 1);
    return 0;
}
inline int strncpy_s(char *dst, size_t size, const char *src, size_t count)
{
    if (!dst || !size)
        return 22;
    if (!src) {
        dst[0] = 0;
        return 22;
    }
    size_t length = strnlen(src, count == _TRUNCATE ? size - 1 : count);
    if (length >= size) {
        if (count != _TRUNCATE) {
            dst[0] = 0;
            return 34;
        }
        length = size - 1;
    }
    memcpy(dst, src, length);
    dst[length] = 0;
    return 0;
}
inline int wcstombs_s(size_t *converted, char *dst, size_t size, const wchar_t *src, size_t count)
{
    if (!dst || !size || !src)
        return 22;
    const size_t limit = count < size ? count : size - 1;
    size_t written = wcstombs(dst, src, limit);
    if (written == (size_t)-1) {
        dst[0] = 0;
        written = 0;
    }
    dst[written < size ? written : size - 1] = 0;
    if (converted)
        *converted = written + 1;
    return 0;
}

// MSVC's 64-bit integer suffix (the FSR 3 provider's id, 0xF5A5'CA1Eui64), as a literal operator.
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wliteral-suffix"
constexpr unsigned long long operator""ui64(unsigned long long value)
{
    return value;
}
#pragma GCC diagnostic pop

// 4. The opaque context storage: FfxFsr3UpscalerContext is FFX_SDK_DEFAULT_CONTEXT_SIZE (128 Ki) uint32s, sized for
//    Windows' 2-byte wchar_t; with Linux's 4-byte wchar_t the private context it holds (pipeline and resource names)
//    is 837,824 bytes, and AMD's static assert in ffxFsr3UpscalerContextCreate refuses it. The library alone makes and
//    reads these contexts (the core holds only ffxContext handles), so it doubles the size: ffx_internal_types.h is
//    included here first (#pragma once keeps the redefinition) and the value replaced.
#include "api/internal/ffx_internal_types.h"
#undef FFX_SDK_DEFAULT_CONTEXT_SIZE
#define FFX_SDK_DEFAULT_CONTEXT_SIZE (1024 * 256)

#include "ffx_api.h"

class ffxProvider;
struct Allocator;

// AMD's driver-side provider slot (see 3. above): never valid on Linux.
template <class Base = ffxProvider, class Alloc = Allocator>
class SrpssFfxNoExternalProvider final : public Base
{
public:
    SrpssFfxNoExternalProvider(void *, uint64_t) : Base(0, 0, "") {}
    bool Valid() const { return false; }
    ffxReturnCode_t CreateContext(ffxContext *, ffxCreateContextDescHeader *, Alloc &) override
    {
        return FFX_API_RETURN_NO_PROVIDER;
    }
    ffxReturnCode_t DestroyContext(ffxContext *, Alloc &) override { return FFX_API_RETURN_NO_PROVIDER; }
    ffxReturnCode_t Configure(ffxContext *, const ffxConfigureDescHeader *) const override
    {
        return FFX_API_RETURN_NO_PROVIDER;
    }
    ffxReturnCode_t Query(ffxContext *, ffxQueryDescHeader *) const override { return FFX_API_RETURN_NO_PROVIDER; }
    ffxReturnCode_t Dispatch(ffxContext *, const ffxDispatchDescHeader *) const override
    {
        return FFX_API_RETURN_NO_PROVIDER;
    }
};
#define ffxProviderExternal SrpssFfxNoExternalProvider<>
#endif // __cplusplus
