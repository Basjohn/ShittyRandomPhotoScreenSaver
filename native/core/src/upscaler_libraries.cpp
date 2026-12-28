// NVIDIA's and AMD's libraries as the core loads them: upscaler_libraries.h has the contract.
#include "upscaler_libraries.h"

#include <QtCore/QFileInfo>
#include <QtCore/QStandardPaths>

namespace srpss_core {

#if defined(SRPSS_HAS_DLSS)
QString hexResult(unsigned long long value)
{
    return QStringLiteral("0x%1").arg(value, 8, 16, QLatin1Char('0'));
}

QString ngxDataPath()
{
    QString base = QStandardPaths::writableLocation(QStandardPaths::CacheLocation);
    if (base.isEmpty())
        base = QDir::tempPath();
    const QString path = QDir(base).filePath(QStringLiteral("srpss_ngx"));
    QDir().mkpath(path);
    return path;
}

#endif

#if defined(SRPSS_HAS_DLSS) || defined(SRPSS_HAS_FSR)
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
#endif

#if defined(SRPSS_HAS_FSR)
void *openFfxLoader(const QString &dir, ffxFunctions *functions, QString *why)
{
    *functions = {};
    const QString path = QDir(dir).filePath(QString::fromLatin1(kFfxLoaderName));
#if defined(_WIN32)
    HMODULE library = LoadLibraryW(reinterpret_cast<LPCWSTR>(QDir::toNativeSeparators(path).utf16()));
    if (library)
        ffxLoadFunctions(functions, library);
    else if (why)
        *why = QStringLiteral("%1 is not beside the module").arg(QLatin1String(kFfxLoaderName));
#else
    void *library = dlopen(path.toLocal8Bit().constData(), RTLD_NOW | RTLD_LOCAL);
    if (library) {
        functions->CreateContext = reinterpret_cast<PfnFfxCreateContext>(dlsym(library, "ffxCreateContext"));
        functions->DestroyContext = reinterpret_cast<PfnFfxDestroyContext>(dlsym(library, "ffxDestroyContext"));
        functions->Configure = reinterpret_cast<PfnFfxConfigure>(dlsym(library, "ffxConfigure"));
        functions->Query = reinterpret_cast<PfnFfxQuery>(dlsym(library, "ffxQuery"));
        functions->Dispatch = reinterpret_cast<PfnFfxDispatch>(dlsym(library, "ffxDispatch"));
    } else if (why) {
        const char *error = dlerror();
        *why = QStringLiteral("%1 is not beside the module (%2)")
                   .arg(QLatin1String(kFfxLoaderName), QString::fromLocal8Bit(error ? error : "dlopen failed"));
    }
#endif
    return reinterpret_cast<void *>(library);
}

void closeFfxLoader(void *library)
{
    if (!library)
        return;
#if defined(_WIN32)
    FreeLibrary(static_cast<HMODULE>(library));
#else
    dlclose(library);
#endif
}
#endif

#if defined(SRPSS_HAS_DLSS)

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
        b.requirements = reinterpret_cast<SrpssNgxRequirementsFn>(symbol("srpss_ngx_requirements"));
        b.init = reinterpret_cast<SrpssNgxInitFn>(symbol("srpss_ngx_init"));
        b.optimal = reinterpret_cast<SrpssNgxOptimalFn>(symbol("srpss_ngx_optimal"));
        b.create = reinterpret_cast<SrpssNgxCreateFn>(symbol("srpss_ngx_create"));
        b.evaluate = reinterpret_cast<SrpssNgxEvaluateFn>(symbol("srpss_ngx_evaluate"));
        b.release = reinterpret_cast<SrpssNgxReleaseFn>(symbol("srpss_ngx_release"));
        b.messages = reinterpret_cast<SrpssNgxMessagesFn>(symbol("srpss_ngx_messages"));
        b.shutdown = reinterpret_cast<SrpssNgxShutdownFn>(symbol("srpss_ngx_shutdown"));
        if (!b.instanceExtensions || !b.deviceExtensions || !b.facts || !b.requirements || !b.init || !b.optimal
            || !b.create
            || !b.evaluate || !b.release || !b.messages || !b.shutdown) {
            b = Bridge {};
            b.why = QStringLiteral("the NGX bridge lacks an entry point");
        }
        return b;
    }();
    return loaded;
}
#endif

} // namespace srpss_core
