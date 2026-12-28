// NVIDIA's and AMD's libraries as the core loads them: the NGX bridge and FFX's loader, both from the module's own
// folder, never linked. Asked by the upscale step (upscalers.cpp) and by the checks' facts and bench
// (upscalers_harness.cpp). It brings the two SDKs' headers, each only where its upscaler is built in.
#pragma once

#include <QtCore/QDir>
#include <QtCore/QString>

#include <vulkan/vulkan.h>

#if defined(SRPSS_HAS_DLSS)
#include "../ngx_bridge/ngx_bridge.h"
#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX // this header may stand before Qt's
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
#ifndef NOMINMAX
#define NOMINMAX // this header may stand before Qt's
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

#if defined(SRPSS_HAS_DLSS)
QString hexResult(unsigned long long value); // an NGX result, "0x..."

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
QString ngxDataPath();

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

const Bridge &bridge();
#endif

#if defined(SRPSS_HAS_DLSS) || defined(SRPSS_HAS_FSR)
// The folder the core module itself was loaded from (its bridge and the upscalers' runtimes sit beside it).
QString coreModuleDir();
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
void *openFfxLoader(const QString &dir, ffxFunctions *functions, QString *why);
void closeFfxLoader(void *library);
#endif

} // namespace srpss_core
