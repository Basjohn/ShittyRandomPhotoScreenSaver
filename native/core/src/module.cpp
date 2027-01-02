// The SRPSS native core (D5.7): the product's CPython extension module (stable ABI, abi3). It links the same Qt DLLs
// PySide6 ships and talks to PySide6 objects only through raw pointers from shiboken6.getCppPointer(), so no
// shiboken-generated binding is needed (the P1 spike's binding approach, Native_Core_P1_Spike.md).
//
// Its one Python importer is rendering/native/ (loader.py and hosts.py), which checks what runtime_info() reports (the
// Qt versions, the ABI, the MSVC runtime the process loaded) and fails in one place with one reason.
//
// The entries the program calls stand here: hosts and their frame driver (host_adapter.h, frame_driver.h), the Vulkan
// instance and its devices (vulkan_context.h), the composite items and what they draw, a generic mode or Spectrum
// (composite.h, mode_content.h, spectrum.h), the backdrop (backdrop.h), the GPU timer (gpu_timer.h), the pipelines made
// ahead (pipeline_door.h, pipeline_prepare.h), the jobs' and the upscalers' states. What only a check, a tool or a test
// calls stands in module_harness*.cpp; both tables are one module's.
//
// Every entry runs on the GUI thread (a packet reader's entries on the thread that owns it). The ones that wait for the
// hidden host's render thread release the GIL while they wait; the render thread itself never takes it (D5.4).
#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include "abi.h"
#include "backdrop.h"
#include "composite.h"
#include "compute_passes.h"
#include "geometry_arena.h"
#include "gl_warm.h"
#include "gpu_timer.h"
#include "host_adapter.h"
#include "item_notifier.h"
#include "job_service.h"
#include "mesh_buffers.h"
#include "mode_content.h"
#include "mode_schema.h"
#include "module_harness.h"
#include "module_shared.h"
#include "packet_reader.h"
#include "pipeline_cache.h"
#include "pipeline_door.h"
#include "pipeline_prepare.h"
#include "pipeline_recipe.h"
#include "post_stages.h"
#include "rhi_owned.h"
#include "scene_targets.h"
#include "spectrum.h"
#include "surfaces.h"
#include "upscalers.h"
#include "vulkan_context.h"
#include "window_frame.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QHash>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>
#include <QtCore/QObject>
#include <QtCore/QPointer>
#include <QtCore/QString>
#include <QtCore/QStringList>
#include <QtCore/QtGlobal>
#include <QtQuick/QQuickItem>
#include <QtGui/QWindow>

#include <cmath>
#include <cstring>
#include <iterator>
#include <memory>

#ifdef Q_OS_WIN
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#elif defined(Q_OS_LINUX)
#include <QtCore/QFileInfo>
#include <QtCore/QList>
#include <dlfcn.h>
#include <link.h>
#endif

using namespace srpss_module;

namespace {

#ifdef Q_OS_WIN
QString loadedModulePath(const wchar_t *name)
{
    HMODULE module = GetModuleHandleW(name);
    if (!module)
        return QString();
    wchar_t buffer[MAX_PATH * 2];
    const DWORD n = GetModuleFileNameW(module, buffer, DWORD(std::size(buffer)));
    return QString::fromWCharArray(buffer, int(n));
}
#else
QString canonicalOrigin(const QString &reported, QString *error)
{
    const QFileInfo file(reported);
    if (reported.isEmpty() || !file.isAbsolute()) {
        *error = QStringLiteral("the loaded image reports no absolute path");
        return {};
    }
    const QString canonical = file.canonicalFilePath();
    if (canonical.isEmpty() || !file.isFile()) {
        *error = QStringLiteral("the loaded image path is not an existing regular file: %1").arg(reported);
        return {};
    }
    return canonical;
}

QString ownModulePath(QString *reported, QString *error)
{
    Dl_info info = {};
    if (!dladdr(reinterpret_cast<const void *>(&ownModulePath), &info) || !info.dli_fname) {
        *error = QStringLiteral("dladdr could not locate the native module");
        return {};
    }
    *reported = QString::fromLocal8Bit(info.dli_fname);
    return canonicalOrigin(*reported, error);
}

struct LoadedImage {
    QString reported, canonical, error;
    quint64 address = 0;
};

const char *const kLinuxLibraries[] = { "libQt6Core.so.6", "libQt6Gui.so.6", "libQt6Qml.so.6", "libQt6Quick.so.6",
                                      "libstdc++.so.6", "libgcc_s.so.1", "libc.so.6", "libvulkan.so.1" };
using LoadedImages = QHash<QString, QList<LoadedImage>>;

bool libraryBasename(const QString &name, const QString &wanted)
{
    if (name == wanted)
        return true;
    if (!name.startsWith(wanted + QLatin1Char('.')))
        return false;
    const QStringList parts = name.mid(wanted.size() + 1).split(QLatin1Char('.'));
    for (const QString &part : parts) {
        if (part.isEmpty())
            return false;
        for (QChar c : part) {
            if (c < QLatin1Char('0') || c > QLatin1Char('9'))
                return false;
        }
    }
    return true;
}

int collectLoadedImage(dl_phdr_info *info, size_t, void *context)
{
    if (!info->dlpi_name || !*info->dlpi_name)
        return 0;
    const QString reported = QString::fromLocal8Bit(info->dlpi_name);
    const QString basename = QFileInfo(reported).fileName();
    auto *images = static_cast<LoadedImages *>(context);
    for (const char *label : kLinuxLibraries) {
        const QString wanted = QString::fromLatin1(label);
        if (!libraryBasename(basename, wanted))
            continue;
        LoadedImage image;
        image.reported = reported;
        image.address = quint64(info->dlpi_addr);
        image.canonical = canonicalOrigin(reported, &image.error);
        (*images)[wanted].append(image); // distinct loader entries remain distinct, even with the same path
    }
    return 0;
}

void linuxRuntimeInfo(PyObject *d)
{
    put(d, "platform", PyUnicode_FromString("linux"));
    put(d, "architecture", PyUnicode_FromString("x86_64"));
#if defined(__clang__)
    put(d, "compiler", Py_BuildValue("{s:s,s:s,s:i,s:i,s:i}", "id", "clang", "version", __clang_version__,
                                    "major", __clang_major__, "minor", __clang_minor__, "patch", __clang_patchlevel__));
#else
    put(d, "compiler", Py_BuildValue("{s:s,s:s,s:i,s:i,s:i}", "id", "gcc", "version", __VERSION__,
                                    "major", __GNUC__, "minor", __GNUC_MINOR__, "patch", __GNUC_PATCHLEVEL__));
#endif
#if defined(__GLIBCXX__) && defined(_GLIBCXX_RELEASE) && defined(_GLIBCXX_USE_CXX11_ABI)
    put(d, "stdlib_compiled", Py_BuildValue("{s:s,s:i,s:i,s:i}", "id", "libstdc++", "headers_release", _GLIBCXX_RELEASE,
                                           "headers_date", __GLIBCXX__, "cxx11_abi", _GLIBCXX_USE_CXX11_ABI));
#else
    put(d, "stdlib_compiled", Py_BuildValue("{s:s,s:s}", "id", "unknown", "reason", "unsupported C++ header metadata"));
#endif
    QString reported, error;
    const QString own = ownModulePath(&reported, &error);
    put(d, "module_path", own.isEmpty() ? (Py_INCREF(Py_None), Py_None) : pyStr(own));
    put(d, "module_path_reported", reported.isEmpty() ? (Py_INCREF(Py_None), Py_None) : pyStr(reported));
    put(d, "module_path_error", error.isEmpty() ? (Py_INCREF(Py_None), Py_None) : pyStr(error));
    LoadedImages images;
    dl_iterate_phdr(&collectLoadedImage, &images);
    PyObject *paths = PyDict_New(), *candidates = PyDict_New(), *statuses = PyDict_New();
    for (const char *label : kLinuxLibraries) {
        const auto list = images.value(QString::fromLatin1(label));
        PyObject *entries = PyList_New(0);
        for (const LoadedImage &image : list) {
            PyObject *entry = PyDict_New();
            put(entry, "reported", pyStr(image.reported));
            put(entry, "path", image.canonical.isEmpty() ? (Py_INCREF(Py_None), Py_None) : pyStr(image.canonical));
            put(entry, "error", image.error.isEmpty() ? (Py_INCREF(Py_None), Py_None) : pyStr(image.error));
            put(entry, "address", PyLong_FromUnsignedLongLong(image.address));
            PyList_Append(entries, entry);
            Py_DECREF(entry);
        }
        put(candidates, label, entries);
        const bool unique = list.size() == 1 && list.first().error.isEmpty();
        put(paths, label, unique ? pyStr(list.first().canonical) : (Py_INCREF(Py_None), Py_None));
        const bool optional = std::strcmp(label, "libvulkan.so.1") == 0;
        const char *state = unique ? "available" : list.isEmpty() ? (optional ? "not_loaded" : "error")
                                                  : list.size() > 1 ? "ambiguous" : "error";
        const QString reason = unique ? QString() : list.isEmpty() ? QStringLiteral("no matching loaded image")
                             : list.size() > 1 ? QStringLiteral("multiple matching loaded images") : list.first().error;
        PyObject *status = Py_BuildValue("{s:s}", "state", state);
        put(status, "reason", reason.isEmpty() ? (Py_INCREF(Py_None), Py_None) : pyStr(reason));
        put(statuses, label, status);
    }
    put(d, "loaded_modules", paths);
    put(d, "loaded_module_candidates", candidates);
    put(d, "loaded_module_status", statuses);
}
#endif

#ifdef Q_OS_WIN
QString ownModulePath()
{
    HMODULE module = nullptr;
    GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                       reinterpret_cast<LPCWSTR>(&ownModulePath), &module);
    wchar_t buffer[MAX_PATH * 2];
    const DWORD n = GetModuleFileNameW(module, buffer, DWORD(std::size(buffer)));
    return QString::fromWCharArray(buffer, int(n));
}
#endif

// ---------------------------------------------------------------- info

// The limits both sides name, under Python's names: rendering/native/mode.py and scene_targets.py,
// core/visualizer_engine/native_schema.py and geometry_arena.py. tests/test_native_core_module.py holds the two equal in
// both directions, so a limit named on one side alone fails there too.
PyObject *namedLimits()
{
    using namespace srpss_core;
    const struct
    {
        const char *name;
        qint64 value;
    } limits[] = {
        { "MAX_PASSES", kMaxModePasses },
        { "MAX_UNREAD", kMaxModeUnread },
        { "MAX_TARGETS", kMaxSceneTargets },
        { "MAX_TARGET_COLOUR", kMaxTargetColour },
        { "MAX_TARGET_SAMPLES", kMaxSceneSamples },
        { "SCENE_BUCKET", kSceneBucket },
        { "MAX_BATCHES", kMaxBatches },
        { "MAX_MESH_ATTRIBUTES", kMaxMeshAttributes },
        { "MAX_PASS_INPUTS", kMaxPassInputs },
        { "MAX_STORAGE_BUFFERS", kMaxStorageBuffers },
        { "MAX_STORAGE_IMAGES", kMaxStorageImages },
        { "MAX_COMPUTE_BINDINGS", kMaxComputeBindings },
        { "MAX_BLOOM_STEPS", kMaxBloomStages },
        { "MAX_DEFOCUS_STEPS", kMaxDefocusStages },
        { "MAX_ENVIRONMENT_STEPS", kMaxEnvironmentStages },
        { "MAX_ENVIRONMENT_SIDE", kMaxEnvironmentSide },
        { "MAX_RECORD_BYTES", kMaxRecordBytes },
        { "MAX_FIELDS", kMaxRecordFields },
        { "MAX_FIELD_COUNT", kMaxFieldCount },
        { "MAX_STREAM_FIELD_COUNT", kMaxStreamFieldCount },
        { "MAX_FAMILIES", kMaxGeometryFamilies },
        { "MAX_BANK_BYTES", qint64(kMaxGeometryBankBytes) },
    };
    PyObject *d = PyDict_New();
    for (const auto &limit : limits)
        put(d, limit.name, PyLong_FromLongLong(limit.value));
    return d;
}

PyObject *runtime_info(PyObject *, PyObject *)
{
    PyObject *d = PyDict_New();
    put(d, "module", PyUnicode_FromString("_srpss_native_core"));
    put(d, "version", PyUnicode_FromString(SRPSS_NATIVE_CORE_VERSION));
    put(d, "abi", PyLong_FromLong(SRPSS_NATIVE_CORE_ABI));
    put(d, "qt_compiled", PyUnicode_FromString(QT_VERSION_STR));
    put(d, "qt_runtime", PyUnicode_FromString(qVersion()));
#ifdef Q_OS_WIN
    put(d, "msc_full_ver", PyLong_FromLong(_MSC_FULL_VER));
#endif
    put(d, "py_limited_api", PyLong_FromLong(Py_LIMITED_API));
    put(d, "with_quick", PyBool_FromLong(1));
    put(d, "limits", namedLimits());
#ifdef Q_OS_WIN
    put(d, "module_path", pyStr(ownModulePath()));
    PyObject *paths = PyDict_New();
    const wchar_t *names[] = { L"Qt6Core.dll",     L"Qt6Gui.dll",       L"Qt6Qml.dll",
                               L"Qt6Quick.dll",    L"msvcp140.dll",     L"msvcp140_1.dll",
                               L"msvcp140_2.dll",  L"vcruntime140.dll", L"vcruntime140_1.dll",
                               L"python3.dll",     L"vulkan-1.dll" };
    for (const wchar_t *name : names) {
        const QString path = loadedModulePath(name);
        const QByteArray key = QString::fromWCharArray(name).toUtf8();
        put(paths, key.constData(), path.isEmpty() ? (Py_INCREF(Py_None), Py_None) : pyStr(path));
    }
    put(d, "loaded_modules", paths);
#else
    linuxRuntimeInfo(d);
#endif
    return d;
}

// ---------------------------------------------------------------- D6: the Vulkan instance

PyObject *vulkan_instance_create(PyObject *, PyObject *args)
{
    int validation = 0;
    int shaderAccesses = 0;
    if (!PyArg_ParseTuple(args, "|pp", &validation, &shaderAccesses))
        return nullptr;
    return pyJson(srpss_core::vulkanInstanceCreateJson(validation != 0, shaderAccesses != 0));
}

PyObject *vulkan_instance_destroy(PyObject *, PyObject *)
{
    return pyJson(srpss_core::vulkanInstanceDestroyJson());
}

PyObject *vulkan_keep_window_devices(PyObject *, PyObject *args)
{
    int most = 0;
    if (!PyArg_ParseTuple(args, "i", &most))
        return nullptr;
    return pyJson(srpss_core::keepWindowDevicesJson(most));
}

// ---------------------------------------------------------------- the host adapter (D5.1) and the frame driver (D5.2)

PyObject *host_attach(PyObject *, PyObject *args)
{
    const char *kindText = nullptr;
    unsigned long long address = 0;
    int width = 0;
    int height = 0;
    int threaded = 1;
    double dpr = 1.0;
    int timestamps = 0;
    if (!PyArg_ParseTuple(args, "s|Kiipdp", &kindText, &address, &width, &height, &threaded, &dpr, &timestamps))
        return nullptr;
    srpss_core::HostKind kind;
    if (!srpss_core::parseHostKind(kindText, &kind)) {
        PyErr_Format(PyExc_ValueError, "unknown host kind '%s' (the hosts are 'window' and 'hidden')", kindText);
        return nullptr;
    }
    QString error;
    std::shared_ptr<srpss_core::Host> host;
    if (kind == srpss_core::HostKind::Window) {
        if (address == 0) {
            PyErr_SetString(PyExc_ValueError, "no window: a window host hands over its QQuickWindow");
            return nullptr;
        }
        if (timestamps) {
            PyErr_SetString(PyExc_ValueError, "a window's QRhi timestamps are its own graphics configuration, set "
                                              "before it is first shown (QQuickGraphicsConfiguration.setTimestamps)");
            return nullptr;
        }
        QObject *object = reinterpret_cast<QObject *>(static_cast<quintptr>(address));
        std::unique_ptr<srpss_core::WindowHost> created = srpss_core::WindowHost::create(object, &error);
        if (!created) {
            PyErr_SetString(error.startsWith(QStringLiteral("a host hands over")) ? PyExc_TypeError
                                                                                    : PyExc_RuntimeError,
                            error.toUtf8().constData());
            return nullptr;
        }
        host = std::move(created);
    } else {
        if (address != 0) {
            PyErr_SetString(PyExc_ValueError, "a hidden host owns its window: pass no window, only a size");
            return nullptr;
        }
        if (width < 1 || height < 1) {
            PyErr_SetString(PyExc_ValueError, "a hidden host needs a width and a height");
            return nullptr;
        }
        std::unique_ptr<srpss_core::HiddenHost> created;
        Py_BEGIN_ALLOW_THREADS
        created = srpss_core::HiddenHost::create(width, height, threaded != 0, dpr, &error, timestamps != 0);
        Py_END_ALLOW_THREADS
        if (!created)
            return runtimeError(error);
        host = std::move(created);
    }
    const qint64 handle = hosts().next++;
    hosts().live.insert(handle, host);
    return PyLong_FromLongLong(handle);
}

PyObject *host_state(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::Host *host = hostOf(handle);
    if (!host)
        return nullptr;
    return pyJson(host->stateJson());
}

PyObject *host_set_content(PyObject *, PyObject *args)
{
    long long handle = 0;
    unsigned long long address = 0;
    if (!PyArg_ParseTuple(args, "LK", &handle, &address))
        return nullptr;
    srpss_core::HiddenHost *host = hiddenOf(handle);
    if (!host)
        return nullptr;
    auto *item = qobject_cast<QQuickItem *>(reinterpret_cast<QObject *>(static_cast<quintptr>(address)));
    if (address != 0 && !item) {
        PyErr_SetString(PyExc_TypeError, "the content is a QQuickItem");
        return nullptr;
    }
    QString error;
    if (!host->setContent(item, &error))
        return runtimeError(error);
    Py_RETURN_NONE;
}

// A frame deadline in seconds (host_frames, host_read): absent, the core's own (kHiddenFrameDeadlineMs).
bool frameDeadline(double seconds, int *deadlineMs)
{
    if (seconds < 0) {
        *deadlineMs = srpss_core::kHiddenFrameDeadlineMs;
        return true;
    }
    if (!(seconds >= 0.001 && seconds <= 3600.0)) {
        PyErr_SetString(PyExc_ValueError, "a frame deadline is 0.001 to 3600 s");
        return false;
    }
    *deadlineMs = int(std::ceil(seconds * 1000.0));
    return true;
}

PyObject *host_frames(PyObject *, PyObject *args)
{
    long long handle = 0;
    int count = 1;
    double seconds = -1.0;
    int deadlineMs = 0;
    if (!PyArg_ParseTuple(args, "L|id", &handle, &count, &seconds) || !frameDeadline(seconds, &deadlineMs))
        return nullptr;
    srpss_core::HiddenHost *host = hiddenOf(handle);
    if (!host)
        return nullptr;
    QString error;
    bool ok = false;
    Py_BEGIN_ALLOW_THREADS
    ok = host->frames(count, &error, deadlineMs);
    Py_END_ALLOW_THREADS
    if (!ok)
        return runtimeError(error);
    Py_RETURN_NONE;
}

PyObject *host_set_dpr(PyObject *, PyObject *args)
{
    long long handle = 0;
    double dpr = 1.0;
    if (!PyArg_ParseTuple(args, "Ld", &handle, &dpr))
        return nullptr;
    srpss_core::HiddenHost *host = hiddenOf(handle);
    if (!host)
        return nullptr;
    QString error;
    bool ok = false;
    Py_BEGIN_ALLOW_THREADS
    ok = host->setDevicePixelRatio(dpr, &error);
    Py_END_ALLOW_THREADS
    if (!ok)
        return runtimeError(error);
    Py_RETURN_NONE;
}

PyObject *host_read(PyObject *, PyObject *args)
{
    long long handle = 0;
    double seconds = -1.0;
    int deadlineMs = 0;
    if (!PyArg_ParseTuple(args, "L|d", &handle, &seconds) || !frameDeadline(seconds, &deadlineMs))
        return nullptr;
    srpss_core::HiddenHost *host = hiddenOf(handle);
    if (!host)
        return nullptr;
    srpss_core::QuickReadback read;
    QString error;
    bool ok = false;
    Py_BEGIN_ALLOW_THREADS
    ok = host->readFrame(&read, &error, deadlineMs);
    Py_END_ALLOW_THREADS
    if (!ok)
        return runtimeError(error);
    PyObject *d = PyDict_New();
    put(d, "rgba", PyBytes_FromStringAndSize(read.rgba.constData(), Py_ssize_t(read.rgba.size())));
    put(d, "width", PyLong_FromLong(read.width));
    put(d, "height", PyLong_FromLong(read.height));
    put(d, "y_up_in_framebuffer", PyBool_FromLong(read.yUpInFramebuffer ? 1 : 0));
    put(d, "frame", PyLong_FromLongLong(read.frame));
    put(d, "prime", pyStr(read.prime));
    return d;
}

PyObject *host_close(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    std::shared_ptr<srpss_core::Host> host = hosts().live.take(handle);
    if (!host) {
        PyErr_Format(PyExc_KeyError, "no host %lld (closed, or never created)", handle);
        return nullptr;
    }
    QJsonObject record;
    Py_BEGIN_ALLOW_THREADS
    if (auto *hidden = dynamic_cast<srpss_core::HiddenHost *>(host.get())) {
        record = hidden->close();
    } else if (host->attached()) {
        QString ignored;
        host->detach(&ignored);
    }
    record.insert(QStringLiteral("state"), host->stateJson());
    host.reset();
    Py_END_ALLOW_THREADS
    return pyJson(record);
}

// ---------------------------------------------------------------- the GPU timer (N2.6) and its known-cost pass

PyObject *host_gpu_timer(PyObject *, PyObject *args)
{
    long long handle = 0;
    const char *config = "";
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "Ls#", &handle, &config, &length))
        return nullptr;
    srpss_core::Host *host = hostOf(handle);
    if (!host)
        return nullptr;
    srpss_core::GpuTimerConfig parsed;
    QString error;
    if (!srpss_core::GpuTimerConfig::fromJson(QByteArray(config, qsizetype(length)), &parsed, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    if (!host->setGpuTimer(parsed, &error))
        return runtimeError(error);
    Py_RETURN_NONE;
}

PyObject *host_gpu_samples(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::Host *host = hostOf(handle);
    if (!host)
        return nullptr;
    const QList<srpss_core::GpuTimingSample> samples = host->takeGpuSamples();
    PyObject *list = PyList_New(Py_ssize_t(samples.size()));
    if (!list)
        return nullptr;
    for (qsizetype i = 0; i < samples.size(); ++i) {
        const srpss_core::GpuTimingSample &s = samples.at(i);
        // N5.2h: a ScenePass figure's unit (pass, part) rides as the row's last two items (-1, 0 for every other kind).
        // count_scene_passes: a counted unit's row goes on with its six counts (GpuPassCounts).
        const srpss_core::GpuPassCounts &c = s.counts;
        PyObject *row = c.fragments < 0
            ? Py_BuildValue("(iLLLii)", s.kind, (long long)s.frame, (long long)s.readAt, (long long)s.nanoseconds,
                            s.pass, s.part)
            : Py_BuildValue("(iLLLiiLLLLLL)", s.kind, (long long)s.frame, (long long)s.readAt,
                            (long long)s.nanoseconds, s.pass, s.part, (long long)c.vertices,
                            (long long)c.primitivesIn, (long long)c.primitives, (long long)c.fragments,
                            (long long)c.compute, (long long)c.samplesPassed);
        if (!row) {
            Py_DECREF(list);
            return nullptr;
        }
        PyList_SetItem(list, Py_ssize_t(i), row); // steals the reference
    }
    return list;
}

PyObject *host_phase_stamps(PyObject *, PyObject *args)
{
    long long handle = 0;
    int on = 0;
    if (!PyArg_ParseTuple(args, "Lp", &handle, &on))
        return nullptr;
    srpss_core::Host *host = hostOf(handle);
    if (!host)
        return nullptr;
    QString error;
    if (!host->setPhaseStamps(on != 0, &error))
        return runtimeError(error);
    Py_RETURN_NONE;
}

PyObject *host_take_phase_stamps(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::Host *host = hostOf(handle);
    if (!host)
        return nullptr;
    qint64 dropped = 0;
    const QList<srpss_core::PhaseStamp> stamps = host->takePhaseStamps(&dropped);
    PyObject *list = PyList_New(Py_ssize_t(stamps.size()));
    if (!list)
        return nullptr;
    for (qsizetype i = 0; i < stamps.size(); ++i) {
        const srpss_core::PhaseStamp &s = stamps.at(i);
        PyObject *row = Py_BuildValue("(iLL)", s.phase, (long long)s.cycle, (long long)s.ns);
        if (!row) {
            Py_DECREF(list);
            return nullptr;
        }
        PyList_SetItem(list, Py_ssize_t(i), row); // steals the reference
    }
    PyObject *result = Py_BuildValue("(NL)", list, (long long)dropped);
    return result;
}

PyObject *workNumbers(const srpss_core::FrameWork &work)
{
    PyObject *numbers = PyTuple_New(srpss_core::FrameWork::Counts);
    for (int k = 0; numbers && k < srpss_core::FrameWork::Counts; ++k) {
        PyObject *number = PyLong_FromLongLong(work.n[k]);
        if (!number) {
            Py_DECREF(numbers);
            return nullptr;
        }
        PyTuple_SetItem(numbers, k, number); // steals the reference
    }
    return numbers;
}

PyObject *host_work_counts(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::Host *host = hostOf(handle);
    if (!host)
        return nullptr;
    const srpss_core::WindowWork work = host->work();
    PyObject *shares = PyList_New(Py_ssize_t(work.shares.size()));
    if (!shares)
        return nullptr;
    for (qsizetype i = 0; i < work.shares.size(); ++i) {
        const srpss_core::WindowWork::Share &share = work.shares.at(i);
        PyObject *row = Py_BuildValue("(ssLNN)", share.kind.constData(), share.label.constData(),
                                      (long long)share.work.frames, workNumbers(share.work.last),
                                      workNumbers(share.work.total));
        if (!row) {
            Py_DECREF(shares);
            return nullptr;
        }
        PyList_SetItem(shares, Py_ssize_t(i), row); // steals the reference
    }
    return Py_BuildValue("(LNNN)", (long long)work.whole.frames, workNumbers(work.whole.last),
                         workNumbers(work.whole.total), shares);
}

PyObject *monotonic_ns(PyObject *, PyObject *)
{
    return PyLong_FromLongLong(srpss_core::monotonicNs());
}

// ---------------------------------------------------------------- the composite (D5.2, N2.4)

PyObject *composite_create(PyObject *, PyObject *args)
{
    unsigned long long address = 0;
    if (!PyArg_ParseTuple(args, "K", &address))
        return nullptr;
    auto *parent = qobject_cast<QQuickItem *>(reinterpret_cast<QObject *>(static_cast<quintptr>(address)));
    if (!address || !parent) {
        PyErr_SetString(PyExc_TypeError, "a composite is placed in a QQuickItem: pass its address");
        return nullptr;
    }
    auto *item = new srpss_core::CompositeItem(parent); // owned by its parent item (QObject parent) and deletable here
    const qint64 handle = composites().next++;
    composites().live.insert(handle, QPointer<srpss_core::CompositeItem>(item));
    // GUI thread, as every delete of a QQuickItem; composite_destroy takes the entry first, so this finds none then.
    QObject::connect(item, &QObject::destroyed, [handle]() { composites().live.remove(handle); });
    return PyLong_FromLongLong(handle);
}

PyObject *composite_set(PyObject *, PyObject *args)
{
    long long handle = 0;
    const char *config = "";
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "Ls#", &handle, &config, &length))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    srpss_core::CompositeConfig updated = item->config();
    QString error;
    if (!srpss_core::CompositeConfig::update(QByteArray(config, qsizetype(length)), &updated, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    item->apply(updated);
    Py_RETURN_NONE;
}

PyObject *composite_state(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    return pyJson(item->stateJson());
}

PyObject *composite_destroy(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    if (!compositeWasIssued(handle)) {
        PyErr_Format(PyExc_KeyError, "no composite %lld (never created)", handle);
        return nullptr;
    }
    // False: the item is gone already (destroyed, or deleted with its parent item, which took its entry).
    QPointer<srpss_core::CompositeItem> item = composites().live.take(handle);
    const bool deleted = !item.isNull();
    delete item.data(); // GUI thread: Qt Quick releases its node on the render thread at the next sync
    return PyBool_FromLong(deleted ? 1 : 0);
}

// ---------------------------------------------------------------- Spectrum on a composite (N2.5)

PyObject *composite_spectrum_bind(PyObject *, PyObject *args)
{
    long long handle = 0;
    const char *name = nullptr;
    const char *config = "";
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "Ls|s#", &handle, &name, &config, &length))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    srpss_core::PacketReaderConfig parsed;
    QString error;
    if (length && !srpss_core::PacketReaderConfig::fromJson(QByteArray(config, qsizetype(length)), &parsed, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    if (!item->bindSpectrum(QString::fromUtf8(name), parsed, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    Py_RETURN_NONE;
}

PyObject *composite_spectrum_unbind(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    item->unbindSpectrum();
    Py_RETURN_NONE;
}

PyObject *composite_spectrum_present(PyObject *, PyObject *args)
{
    long long handle = 0;
    const char *config = "";
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "Ls#", &handle, &config, &length))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    srpss_core::SpectrumPresentation presentation;
    QString error;
    if (!srpss_core::SpectrumPresentation::fromJson(QByteArray(config, qsizetype(length)), &presentation, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    if (!item->presentSpectrum(presentation, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    Py_RETURN_NONE;
}

PyObject *composite_window_pixels(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    const QSize pixels = item->windowPixels();
    if (!pixels.isValid())
        Py_RETURN_NONE;
    return Py_BuildValue("(ii)", pixels.width(), pixels.height());
}

// A generic mode's: the same object, as the core holds a mode's settings.
bool modeSettingsArgument(const char *json, Py_ssize_t length, srpss_core::SettingValues *out)
{
    QJsonObject settings;
    if (!settingsArgument(json, length, &settings))
        return false;
    QString error;
    if (srpss_core::SettingValues::fromJson(settings, out, &error))
        return true;
    PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
    return false;
}

PyObject *composite_spectrum_program(PyObject *, PyObject *args)
{
    long long handle = 0;
    PyObject *pack = nullptr;
    if (!PyArg_ParseTuple(args, "LO", &handle, &pack))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    QByteArray qsb;
    if (!item || !packArgument(pack, &qsb))
        return nullptr;
    QString error;
    if (!item->programSpectrum(qsb, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    Py_RETURN_NONE;
}

PyObject *composite_spectrum_settings(PyObject *, PyObject *args)
{
    long long handle = 0;
    const char *json = "";
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "Ls#", &handle, &json, &length))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    QJsonObject settings;
    if (!item || !settingsArgument(json, length, &settings))
        return nullptr;
    QString error;
    if (!item->settingsSpectrum(settings, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    Py_RETURN_NONE;
}

PyObject *composite_spectrum_drop(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::SpectrumSource *source = spectrumOf(handle);
    if (!source)
        return nullptr;
    source->dropRetainedFrame();
    compositeOf(handle)->update();
    Py_RETURN_NONE;
}

PyObject *composite_update(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    item->update();
    Py_RETURN_NONE;
}

PyObject *composite_label(PyObject *, PyObject *args)
{
    long long handle = 0;
    const char *label = "";
    if (!PyArg_ParseTuple(args, "Ls", &handle, &label))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    item->setLabel(QByteArray(label));
    Py_RETURN_NONE;
}

PyObject *composite_spectrum_retire(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::SpectrumSource *source = spectrumOf(handle);
    if (!source)
        return nullptr;
    source->retireCurrent(); // any thread, never waits (D1)
    Py_RETURN_NONE;
}

// ---------------------------------------------------------------- generic mode content (N2.9)

PyObject *composite_mode_bind(PyObject *, PyObject *args)
{
    long long handle = 0;
    const char *name = nullptr;
    const char *schemaJson = "";
    Py_ssize_t schemaLength = 0;
    const char *config = "";
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "Lss#|s#", &handle, &name, &schemaJson, &schemaLength, &config, &length))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    srpss_core::PacketReaderConfig parsed;
    QString error;
    if (length && !srpss_core::PacketReaderConfig::fromJson(QByteArray(config, qsizetype(length)), &parsed, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    parsed.runtimeSchema = schemaArgument(schemaJson, schemaLength);
    if (!parsed.runtimeSchema)
        return nullptr;
    if (!item->bindMode(QString::fromUtf8(name), parsed, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    Py_RETURN_NONE;
}

PyObject *composite_mode_card(PyObject *, PyObject *args)
{
    long long handle = 0;
    const char *json = "";
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "Ls#", &handle, &json, &length))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    srpss_core::ModeCard card;
    if (!item || !cardArgument(json, length, &card))
        return nullptr;
    QString error;
    if (!item->cardMode(card, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    Py_RETURN_NONE;
}

// ABI 98: a Python bytes object an image points into, held while any thread may still read it. The core lets it go on
// the render or a job thread; the reference is given back by the GUI thread at its next turn, with the GIL taken there
// (D5.4: neither of the others ever takes it).
class PyBytesOwner
{
public:
    explicit PyBytesOwner(PyObject *bytes) : m_bytes(bytes) { Py_INCREF(m_bytes); }
    ~PyBytesOwner()
    {
        PyObject *bytes = m_bytes;
        if (QCoreApplication *app = QCoreApplication::instance())
            QMetaObject::invokeMethod(app, [bytes] { giveBack(bytes); }, Qt::QueuedConnection);
        else
            giveBack(bytes); // no application: no window and no other thread either (the GPU-free checks)
    }
    PyBytesOwner(const PyBytesOwner &) = delete;
    PyBytesOwner &operator=(const PyBytesOwner &) = delete;

private:
    static void giveBack(PyObject *bytes)
    {
        if (!Py_IsInitialized())
            return; // the interpreter went first: nothing of it may be touched
        const PyGILState_STATE state = PyGILState_Ensure();
        Py_DECREF(bytes);
        PyGILState_Release(state);
    }

    PyObject *m_bytes;
};

// Below this an image is copied, as before ABI 98: the copy costs less than the turn that gives a reference back.
constexpr qsizetype kLentPixelBytes = 256 * 1024;

srpss_core::PixelBytes pixelBytes(PyObject *bytes)
{
    const char *data = PyBytes_AsString(bytes);
    const qsizetype size = qsizetype(PyBytes_Size(bytes));
    if (size < kLentPixelBytes)
        return QByteArray(data, size);
    return srpss_core::PixelBytes(data, size, std::make_shared<PyBytesOwner>(bytes));
}

// N4.a: an item's texture from pixels Python holds (RGBA8, rows top first, tight); ABI 98: a photo's are read where they
// are, a small image's are copied.
PyObject *composite_mode_texture(PyObject *, PyObject *args)
{
    long long handle = 0;
    const char *name = nullptr;
    int width = 0;
    int height = 0;
    PyObject *pixels = nullptr;
    int mips = 0;
    int inFrame = 0; // N3.8, a harness control: the in-frame form where the device has a job service
    int halfFloat = 0; // ABI 33: RGBA16F half floats (8 bytes a texel)
    int fullFloat = 0; // ABI 37: RGBA32F floats (16 bytes a texel, no mips)
    int redFloat = 0;  // ABI 48 (N5.5): R32F floats (4 bytes a texel, no mips)
    if (!PyArg_ParseTuple(args, "Ls(ii)O|ppppp", &handle, &name, &width, &height, &pixels, &mips, &inFrame, &halfFloat,
                          &fullFloat, &redFloat))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    if (!PyBytes_Check(pixels)) {
        PyErr_SetString(PyExc_TypeError, "a texture's pixels are bytes (RGBA8, rows top first, tight)");
        return nullptr;
    }
    QString error;
    if (!item->textureMode(QByteArray(name), pixelBytes(pixels), QSize(width, height), mips != 0,
                           &error, inFrame != 0, halfFloat != 0, fullFloat != 0, redFloat != 0)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    Py_RETURN_NONE;
}

// N3.8: the owner's side of the lost edge, a Python callable called on the GUI thread with the lost names. Held, called
// and released on the GUI thread only (ItemNotifier), each time with the GIL taken there; never on the render or the job
// thread (D5.4).
class PyTexturesLostListener final : public srpss_core::TexturesLostListener
{
public:
    explicit PyTexturesLostListener(PyObject *callable) : m_callable(callable) { Py_INCREF(m_callable); }
    ~PyTexturesLostListener() override
    {
        if (!Py_IsInitialized())
            return; // the interpreter went first: nothing of it may be touched
        const PyGILState_STATE state = PyGILState_Ensure();
        Py_DECREF(m_callable);
        PyGILState_Release(state);
    }
    void texturesLost(const QStringList &names) override
    {
        if (!Py_IsInitialized())
            return;
        const PyGILState_STATE state = PyGILState_Ensure();
        PyObject *list = PyList_New(Py_ssize_t(names.size()));
        if (list) {
            for (qsizetype i = 0; i < names.size(); ++i)
                PyList_SetItem(list, Py_ssize_t(i), pyStr(names.at(i)));
            PyObject *result = PyObject_CallFunctionObjArgs(m_callable, list, nullptr);
            if (!result)
                PyErr_WriteUnraisable(m_callable); // an owner's error never escapes into Qt's event loop
            else
                Py_DECREF(result);
            Py_DECREF(list);
        } else {
            PyErr_Clear();
        }
        PyGILState_Release(state);
    }

private:
    PyObject *m_callable;
};

PyObject *composite_mode_on_lost(PyObject *, PyObject *args)
{
    long long handle = 0;
    PyObject *callable = nullptr;
    if (!PyArg_ParseTuple(args, "LO", &handle, &callable))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    if (callable != Py_None && !PyCallable_Check(callable)) {
        PyErr_SetString(PyExc_TypeError, "the lost-texture listener is a callable taking the list of names, or None");
        return nullptr;
    }
    std::shared_ptr<srpss_core::TexturesLostListener> listener;
    if (callable != Py_None)
        listener = std::make_shared<PyTexturesLostListener>(callable);
    QString error;
    if (!item->texturesLostListener(listener, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    Py_RETURN_NONE;
}

// ABI 43 (N5.2g): the ready edge's owner, the same kind of callable (the committed names), GUI thread only.
PyObject *composite_mode_on_ready(PyObject *, PyObject *args)
{
    long long handle = 0;
    PyObject *callable = nullptr;
    if (!PyArg_ParseTuple(args, "LO", &handle, &callable))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    if (callable != Py_None && !PyCallable_Check(callable)) {
        PyErr_SetString(PyExc_TypeError, "the ready listener is a callable taking the list of names, or None");
        return nullptr;
    }
    std::shared_ptr<srpss_core::TexturesLostListener> listener;
    if (callable != Py_None)
        listener = std::make_shared<PyTexturesLostListener>(callable);
    QString error;
    if (!item->texturesReadyListener(listener, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    Py_RETURN_NONE;
}

bool recipeArguments(const char *json, Py_ssize_t length, PyObject *packs, PyObject *blocks,
                     srpss_core::FieldRecipe *out)
{
    QList<QByteArray> packList;
    QList<QByteArray> blockList;
    if (!bytesList(packs, "a field recipe's packs", &packList) || !bytesList(blocks, "a field recipe's blocks",
                                                                             &blockList))
        return false;
    QString error;
    if (!srpss_core::FieldRecipe::fromJson(QByteArray(json, qsizetype(length)), packList, blockList, out, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return false;
    }
    return true;
}

// ABI 43: an item's field (mode_content.h ModeSource::setField): its outputs made from the recipe.
PyObject *composite_mode_field(PyObject *, PyObject *args)
{
    long long handle = 0;
    const char *json = "";
    Py_ssize_t length = 0;
    PyObject *packs = nullptr;
    PyObject *blocks = nullptr;
    PyObject *pixels = Py_None;
    int width = 0;
    int height = 0;
    int inFrame = 0;
    int deadlineMs = 0;
    if (!PyArg_ParseTuple(args, "Ls#OO|O(ii)pi", &handle, &json, &length, &packs, &blocks, &pixels, &width, &height,
                          &inFrame, &deadlineMs))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    srpss_core::PixelBytes bytes;
    if (pixels != Py_None) {
        if (!PyBytes_Check(pixels)) {
            PyErr_SetString(PyExc_TypeError, "a field's input pixels are bytes (RGBA8, rows top first, tight) or None");
            return nullptr;
        }
        bytes = pixelBytes(pixels);           // ABI 98: the picture its texture reads too, not another copy
    }
    auto recipe = std::make_shared<srpss_core::FieldRecipe>();
    if (!recipeArguments(json, length, packs, blocks, recipe.get()))
        return nullptr;
    QString error;
    if (!item->fieldMode(std::shared_ptr<const srpss_core::FieldRecipe>(recipe), bytes, QSize(width, height),
                         inFrame != 0, deadlineMs, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    Py_RETURN_NONE;
}

// ---------------------------------------------------------------- the job service (N3.8, D9)

QJsonObject jobCountsObject()
{
    QJsonObject o = srpss_core::jobCountsJson();
    o.insert(QStringLiteral("job_images_retiring"), srpss_core::WindowSurfaces::retiringTotal());
    o.insert(QStringLiteral("job_images_left_to_services"), double(srpss_core::WindowSurfaces::leftToServicesTotal()));
    o.insert(QStringLiteral("job_images_released_at_invalidation"),
             double(srpss_core::WindowSurfaces::invalidationReleasedTotal()));
    o.insert(QStringLiteral("job_windows_invalidated"), double(srpss_core::WindowSurfaces::windowsInvalidatedTotal()));
    o.insert(QStringLiteral("readbacks_kept"), double(srpss_core::readbacksKept())); // R-282 audit: QRhi not done
    o.insert(QStringLiteral("job_images_retired_after_invalidation"),
             double(srpss_core::WindowSurfaces::retiredAfterInvalidationTotal()));
    return o;
}

PyObject *job_counts(PyObject *, PyObject *)
{
    return pyJson(jobCountsObject());
}

PyObject *job_services_state(PyObject *, PyObject *args)
{
    int withLog = 0;
    if (!PyArg_ParseTuple(args, "|p", &withLog))
        return nullptr;
    QJsonObject o;
    o.insert(QStringLiteral("services"), srpss_core::JobService::allStatesJson(withLog != 0));
    o.insert(QStringLiteral("counts"), jobCountsObject());
    return pyJson(o);
}

PyObject *job_services_wait_idle(PyObject *, PyObject *args)
{
    int timeoutMs = 5000;
    if (!PyArg_ParseTuple(args, "|i", &timeoutMs))
        return nullptr;
    bool idle = false;
    Py_BEGIN_ALLOW_THREADS
    idle = srpss_core::JobService::waitAllIdle(qMax(0, timeoutMs));
    Py_END_ALLOW_THREADS
    return PyBool_FromLong(idle ? 1 : 0);
}

// ------------------------------------------------- ABI 92: the pipelines noted, and made from a list

PyObject *pyBytes(const QByteArray &bytes)
{
    return PyBytes_FromStringAndSize(bytes.constData(), bytes.size());
}

// `item` goes into the list, or the list goes.
bool addTo(PyObject *list, PyObject *item)
{
    const bool added = item && PyList_Append(list, item) == 0;
    Py_XDECREF(item);
    return added;
}

PyObject *take_pipeline_notes(PyObject *, PyObject *)
{
    const srpss_core::PipelineNotes notes = srpss_core::takePipelineNotes();
    PyObject *pipelines = PyList_New(0);
    PyObject *uses = PyList_New(0);
    bool ok = pipelines && uses;
    for (qsizetype i = 0; ok && i < notes.pipelines.size(); ++i) {
        const srpss_core::PipelineNote &note = notes.pipelines.at(i);
        ok = addTo(pipelines, Py_BuildValue("(NNsd)", pyBytes(note.key), pyBytes(note.recipe),
                                            srpss_core::pipelineAskerName(note.asker), note.ms));
    }
    for (qsizetype i = 0; ok && i < notes.uses.size(); ++i) {
        const srpss_core::PipelineUse &use = notes.uses.at(i);
        ok = addTo(uses, Py_BuildValue("(NN)", pyStr(QString::fromUtf8(use.label)), pyBytes(use.key)));
    }
    if (ok)
        return Py_BuildValue("(NN)", pipelines, uses);
    Py_XDECREF(pipelines);
    Py_XDECREF(uses);
    return nullptr;
}

PyObject *pipelines_in_flight(PyObject *, PyObject *)
{
    return PyLong_FromLong(srpss_core::pipelinesInFlight());
}

PyObject *pipeline_recipe_facts(PyObject *, PyObject *args)
{
    const char *data = nullptr;
    Py_ssize_t size = 0;
    if (!PyArg_ParseTuple(args, "y#", &data, &size))
        return nullptr;
    const QByteArray bytes(data, qsizetype(size));
    srpss_core::PipelineRecipe recipe;
    QString why;
    if (!srpss_core::readRecipe(bytes, &recipe, &why)) {
        PyErr_SetString(PyExc_ValueError, why.toUtf8().constData());
        return nullptr;
    }
    QJsonObject facts = srpss_core::recipeJson(recipe);
    facts.insert(QStringLiteral("key"), QString::fromLatin1(srpss_core::recipeKey(bytes).toHex()));
    return pyJson(facts);
}

PyObject *core_shader_names(PyObject *, PyObject *)
{
    return pyJson(srpss_core::coreShaderNames());
}

PyObject *pipeline_head(PyObject *, PyObject *args)
{
    unsigned long long device = 0;
    if (!PyArg_ParseTuple(args, "K", &device))
        return nullptr;
    return pyJson(srpss_core::pipelineHeadJson(quint64(device)));
}

// One entry of a list, for a running window and for the preparer alike.
bool listedArgument(PyObject *entry, srpss_core::ListedRecipe *out)
{
    PyObject *key = nullptr;
    PyObject *recipe = nullptr;
    PyObject *packs = nullptr;
    if (PyTuple_Check(entry) && PyTuple_Size(entry) == 3) {
        key = PyTuple_GetItem(entry, 0);      // borrowed, as the next two
        recipe = PyTuple_GetItem(entry, 1);
        packs = PyTuple_GetItem(entry, 2);
    }
    if (!key || !recipe || !packs || !PyBytes_Check(key) || !PyBytes_Check(recipe)) {
        PyErr_SetString(PyExc_TypeError, "a listed pipeline is (key, recipe, packs), the first two bytes as noted");
        return false;
    }
    return packArgument(key, &out->key) && packArgument(recipe, &out->recipe) && packsArgument(packs, &out->packs);
}

PyObject *prepare_open(PyObject *, PyObject *args)
{
    int nullBackend = 0;
    if (!PyArg_ParseTuple(args, "|p", &nullBackend))
        return nullptr;
    QJsonObject head;
    QString error;
    Py_BEGIN_ALLOW_THREADS
    head = srpss_core::openPipelinePreparer(nullBackend != 0, &error);
    Py_END_ALLOW_THREADS
    return head.isEmpty() ? runtimeError(error) : pyJson(head);
}

PyObject *prepare_recipe(PyObject *, PyObject *args)
{
    PyObject *entry = nullptr;
    srpss_core::ListedRecipe listed;
    if (!PyArg_ParseTuple(args, "O", &entry) || !listedArgument(entry, &listed))
        return nullptr;
    srpss_core::PreparedRecipe prepared;
    QString error;
    bool open = false;
    Py_BEGIN_ALLOW_THREADS                    // seconds of a driver's compile
    open = srpss_core::prepareRecipe(listed, &prepared, &error);
    Py_END_ALLOW_THREADS
    if (!open)
        return runtimeError(error);
    return Py_BuildValue("(sdN)", srpss_core::primeStateName(prepared.state), prepared.ms, pyStr(prepared.why));
}

PyObject *prepare_close(PyObject *, PyObject *)
{
    QString error;
    bool closed = false;
    Py_BEGIN_ALLOW_THREADS
    closed = srpss_core::closePipelinePreparer(&error);
    Py_END_ALLOW_THREADS
    if (!closed)
        return runtimeError(error);
    Py_RETURN_NONE;
}

PyObject *recipe_list_submit(PyObject *, PyObject *args)
{
    PyObject *sequence = nullptr;
    if (!PyArg_ParseTuple(args, "O", &sequence))
        return nullptr;
    if (!PySequence_Check(sequence) || PyBytes_Check(sequence)) {
        PyErr_SetString(PyExc_TypeError, "a list is a sequence of (key, recipe, packs)");
        return nullptr;
    }
    QList<srpss_core::ListedRecipe> recipes;
    const Py_ssize_t count = PySequence_Size(sequence);
    for (Py_ssize_t i = 0; i < count; ++i) {
        PyObject *item = PySequence_GetItem(sequence, i);
        if (!item)
            return nullptr;
        srpss_core::ListedRecipe listed;
        const bool ok = listedArgument(item, &listed);
        Py_DECREF(item);
        if (!ok)
            return nullptr;
        recipes.append(listed);
    }
    if (count < 0)
        return nullptr;
    QString why;
    const quint64 ticket = srpss_core::submitRecipeList(recipes, &why);
    return Py_BuildValue("(KN)", (unsigned long long)ticket, pyStr(why));
}

PyObject *recipe_list_state(PyObject *, PyObject *args)
{
    unsigned long long ticket = 0;
    if (!PyArg_ParseTuple(args, "K", &ticket))
        return nullptr;
    return pyJson(srpss_core::recipeListJson(quint64(ticket)));
}

PyObject *recipe_list_drop(PyObject *, PyObject *args)
{
    unsigned long long ticket = 0;
    if (!PyArg_ParseTuple(args, "K", &ticket))
        return nullptr;
    srpss_core::dropRecipeList(quint64(ticket));
    Py_RETURN_NONE;
}

PyObject *pipeline_cache_directory(PyObject *, PyObject *args)
{
    const char *directory = nullptr;
    if (!PyArg_ParseTuple(args, "|z", &directory))
        return nullptr;
    if (directory)
        srpss_core::setPipelineCacheDirectory(QString::fromUtf8(directory));
    return pyStr(srpss_core::pipelineCacheDirectory());
}

// ---------------------------------------------------------------- N5.2h Fix 7: the OpenGL program warmer

PyObject *gl_shader_warm(PyObject *, PyObject *args)
{
    PyObject *sequence = nullptr;
    if (!PyArg_ParseTuple(args, "O", &sequence))
        return nullptr;
    // The stable ABI (abi3): PySequence_Size and PySequence_GetItem (a new reference each), never the Fast macros.
    if (!PySequence_Check(sequence) || PyBytes_Check(sequence)) {
        PyErr_SetString(PyExc_TypeError, "gl_shader_warm takes a sequence of stage sets");
        return nullptr;
    }
    const Py_ssize_t count = PySequence_Size(sequence);
    if (count < 0)
        return nullptr;
    QList<srpss_core::GlWarmSet> sets;
    for (Py_ssize_t i = 0; i < count; ++i) {
        PyObject *item = PySequence_GetItem(sequence, i);
        if (!item)
            return nullptr;
        srpss_core::GlWarmSet set;
        const bool ok = packsArgument(item, &set);
        Py_DECREF(item);
        if (!ok)
            return nullptr;
        if (set.isEmpty() || set.size() > 2) {
            PyErr_SetString(PyExc_ValueError, "a stage set is one pack or a vertex and a fragment pack");
            return nullptr;
        }
        sets.append(set);
    }
    int queued = 0;
    QString error;
    if (!srpss_core::glWarmSubmit(sets, &queued, &error)) {
        PyErr_SetString(PyExc_RuntimeError, error.toUtf8().constData());
        return nullptr;
    }
    return PyLong_FromLong(queued);
}

PyObject *composite_mode_texture_remove(PyObject *, PyObject *args)
{
    long long handle = 0;
    const char *name = nullptr;
    if (!PyArg_ParseTuple(args, "Ls", &handle, &name))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    QString error;
    if (!item->removeTextureMode(QByteArray(name), &error)) {
        PyErr_SetString(PyExc_KeyError, error.toUtf8().constData());
        return nullptr;
    }
    Py_RETURN_NONE;
}

// N3.2 (D15 point 2): an item's mesh from bytes Python holds (interleaved f32 records); copied once into the core.
PyObject *composite_mode_mesh(PyObject *, PyObject *args)
{
    long long handle = 0;
    const char *name = nullptr;
    const char *declaration = "";
    Py_ssize_t declarationLength = 0;
    PyObject *vertices = nullptr;
    PyObject *instances = nullptr;
    if (!PyArg_ParseTuple(args, "Lss#O|O", &handle, &name, &declaration, &declarationLength, &vertices, &instances))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    if (!PyBytes_Check(vertices) || (instances && instances != Py_None && !PyBytes_Check(instances))) {
        PyErr_SetString(PyExc_TypeError, "a mesh's vertices (and instances) are bytes (interleaved f32 records)");
        return nullptr;
    }
    // Lent, not copied: the caller holds the bytes for the call, and the mesh takes its own copy (or its welded form).
    const QByteArray v = QByteArray::fromRawData(PyBytes_AsString(vertices), qsizetype(PyBytes_Size(vertices)));
    const QByteArray i = (instances && instances != Py_None)
        ? QByteArray::fromRawData(PyBytes_AsString(instances), qsizetype(PyBytes_Size(instances)))
        : QByteArray();
    QString error;
    if (!item->meshMode(QByteArray(name), QByteArray(declaration, qsizetype(declarationLength)), v, i, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    Py_RETURN_NONE;
}

PyObject *composite_mode_mesh_remove(PyObject *, PyObject *args)
{
    long long handle = 0;
    const char *name = nullptr;
    if (!PyArg_ParseTuple(args, "Ls", &handle, &name))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    QString error;
    if (!item->removeMeshMode(QByteArray(name), &error)) {
        PyErr_SetString(PyExc_KeyError, error.toUtf8().constData());
        return nullptr;
    }
    Py_RETURN_NONE;
}

// ABI 75 (P3), 79 (P4): a method's initialisation ("dlss": NGX's; "fsr": FFX's warm context) started on every device
// the core made, and on each it makes from here (Python calls it for each method a mode draws with, so the first switch
// to that mode finds it ready).
PyObject *upscale_prepare(PyObject *, PyObject *args)
{
    const char *method = "dlss";
    if (!PyArg_ParseTuple(args, "|s", &method))
        return nullptr;
    const QByteArray name(method);
    if (name != "dlss" && name != "fsr") {
        PyErr_SetString(PyExc_ValueError, "upscale_prepare: the method is \"dlss\" or \"fsr\"");
        return nullptr;
    }
    srpss_core::upscalePrepare(name == "fsr" ? srpss_core::UpscaleMethod::Fsr : srpss_core::UpscaleMethod::Dlss);
    Py_RETURN_NONE;
}

// ABI 74 (P3): the upscale steps' state, process-wide: each device's NGX hold (pending, ready, failed with its reason)
// and the frames lifted and evaluated.
PyObject *upscale_state(PyObject *, PyObject *)
{
    return pyJson(srpss_core::upscaleStateJson());
}

// ABI 91: the probe's answer alone, kept for the process.
PyObject *upscale_availability(PyObject *, PyObject *args)
{
    unsigned long long physicalDevice = 0;
    if (!PyArg_ParseTuple(args, "K", &physicalDevice))
        return nullptr;
    return pyJson(srpss_core::upscaleAvailability(quint64(physicalDevice)));
}

PyObject *composite_content_status(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    const srpss_core::StreamSource *source = item->spectrum();
    if (!source)
        source = item->mode();
    if (!source)
        Py_RETURN_NONE;
    const srpss_core::ContentStatus s = source->status();
    // ABI 53: the drawn edge (binds, the drawn frame's bind) and the warm-up's counters follow the first four: the
    // units done (lifetime) and pending, the current build's creates (count, total, longest, fast), then (M2) the
    // build's ordinal, its units, its records spent warming, and the lifetime creates and their total. ABI 59: the
    // build's primes (primed, their compile time, waited, fallen back, skipped), the source's prime edges and units not
    // ended yet. ABI 98: whether the last drawn record drew the program the mode was last given.
    const bool programDrawn = item->mode() && item->mode()->programDrawn();
    return Py_BuildValue("(LLLOLLLLLLLLLLLLLLLLLLLLO)", (long long)s.draws, (long long)s.failures,
                         (long long)s.refusedRun, s.failing ? Py_True : Py_False, (long long)s.binds,
                         (long long)s.drawnBind, (long long)s.warmDone, (long long)s.warmPending,
                         (long long)s.pipelinesCreated, (long long)s.createNs, (long long)s.maxCreateNs,
                         (long long)s.fastCreates, (long long)s.warmBuilds, (long long)s.buildUnits,
                         (long long)s.warmRecords, (long long)s.totalCreated, (long long)s.totalCreateNs,
                         (long long)s.primed, (long long)s.primeNs, (long long)s.primeWaits,
                         (long long)s.primeFallbacks, (long long)s.primeSkipped, (long long)s.primeEdges,
                         (long long)s.primeUnfinished, programDrawn ? Py_True : Py_False);
}

srpss_core::StreamSource *traceSource(long long handle)
{
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    srpss_core::StreamSource *source = item->spectrum();
    return source ? source : item->mode();
}

PyObject *composite_trace_identity_enable(PyObject *, PyObject *args)
{
    long long handle = 0;
    int enabled = 0;
    if (!PyArg_ParseTuple(args, "Lp", &handle, &enabled))
        return nullptr;
    srpss_core::StreamSource *source = traceSource(handle);
    if (!source) {
        if (!PyErr_Occurred())
            PyErr_SetString(PyExc_RuntimeError, "the composite has no stream source to trace");
        return nullptr;
    }
    source->setTraceIdentityEnabled(enabled != 0);
    Py_RETURN_NONE;
}

PyObject *composite_trace_identity(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    const srpss_core::StreamSource *source = traceSource(handle);
    if (!source && PyErr_Occurred())
        return nullptr;
    srpss_core::ContentTraceIdentity identity;
    if (!source || !source->traceIdentity(&identity))
        Py_RETURN_NONE;
    const srpss_core::SlotHead &head = identity.head;
    return Py_BuildValue("(LLOKIIII)", (long long)identity.draws, (long long)identity.bind,
                         identity.valid ? Py_True : Py_False, (unsigned long long)head.sequence,
                         (unsigned int)head.runtimeGeneration, (unsigned int)head.engineGeneration,
                         (unsigned int)head.activationId, (unsigned int)head.modeCode);
}

PyObject *composite_mode_unbind(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    item->unbindMode();
    Py_RETURN_NONE;
}

PyObject *composite_mode_program(PyObject *, PyObject *args)
{
    long long handle = 0;
    const char *json = "";
    Py_ssize_t length = 0;
    PyObject *packs = nullptr;
    const char *settingsJson = nullptr;
    Py_ssize_t settingsLength = 0;
    if (!PyArg_ParseTuple(args, "Ls#O|z#", &handle, &json, &length, &packs, &settingsJson, &settingsLength))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    srpss_core::ModeProgram program;
    if (!item || !programArgument(json, length, packs, &program, &item->unpackedShaders()))
        return nullptr;
    srpss_core::SettingValues settings;
    if (settingsJson && !modeSettingsArgument(settingsJson, settingsLength, &settings))
        return nullptr;
    QString error;
    if (!item->programMode(program, settingsJson ? &settings : nullptr, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    return PyLong_FromUnsignedLongLong(item->mode()->settingsShape());
}

PyObject *composite_mode_settings(PyObject *, PyObject *args)
{
    long long handle = 0;
    const char *json = "";
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "Ls#", &handle, &json, &length))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    srpss_core::SettingValues settings;
    if (!item || !modeSettingsArgument(json, length, &settings))
        return nullptr;
    QString error;
    if (!item->settingsMode(settings, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    return PyLong_FromUnsignedLongLong(item->mode()->settingsShape());
}

PyObject *composite_mode_numbers(PyObject *, PyObject *args)
{
    long long handle = 0;
    unsigned long long shape = 0;
    const char *bytes = nullptr;
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "LKy#", &handle, &shape, &bytes, &length))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    if (length % Py_ssize_t(sizeof(double)) != 0) {
        PyErr_SetString(PyExc_ValueError, "the settings' numbers are doubles, one after another");
        return nullptr;
    }
    QList<double> numbers(qsizetype(length) / qsizetype(sizeof(double)));
    if (length > 0)
        std::memcpy(numbers.data(), bytes, size_t(length));
    QString error;
    bool taken = false;
    if (!item->numbersMode(shape, numbers.constData(), numbers.size(), &taken, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    return PyBool_FromLong(taken);
}

PyObject *composite_mode_drop(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::ModeSource *source = modeOf(handle);
    if (!source)
        return nullptr;
    source->dropRetainedFrame();
    compositeOf(handle)->update();
    Py_RETURN_NONE;
}

PyObject *composite_mode_state(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::ModeSource *source = modeOf(handle);
    if (!source)
        return nullptr;
    return pyJson(source->stateJson());
}

PyObject *composite_mode_retire(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::ModeSource *source = modeOf(handle);
    if (!source)
        return nullptr;
    source->retireCurrent();
    // Audit N38 L4: the owner's lost-texture listener goes with its retire (GUI thread), so no lost edge reaches a
    // retired owner and the core holds no reference to it until the item's deletion.
    source->notifier()->setListener(nullptr);
    Py_RETURN_NONE;
}

// N5.7a: the generic mode drawn as a still (no stream; mode_content.h "Stills"): the background layer's photo.
PyObject *composite_mode_still(PyObject *, PyObject *args)
{
    long long handle = 0;
    int still = 0;
    if (!PyArg_ParseTuple(args, "Lp", &handle, &still))
        return nullptr;
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    QString error;
    if (!item->stillMode(still != 0, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    Py_RETURN_NONE;
}

// ---------------------------------------------------------------- scene targets (N3.1, D14)

// An explicit-size target's size, with no new program (the allocation follows at the next record).
PyObject *composite_mode_target_size(PyObject *, PyObject *args)
{
    long long handle = 0;
    const char *name = nullptr;
    int width = 0;
    int height = 0;
    if (!PyArg_ParseTuple(args, "Ls(ii)", &handle, &name, &width, &height))
        return nullptr;
    srpss_core::ModeSource *source = modeOf(handle);
    if (!source)
        return nullptr;
    QString error;
    if (!source->setTargetSize(QByteArray(name), QSize(width, height), &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    compositeOf(handle)->update();
    Py_RETURN_NONE;
}

// ABI 42 (D3, geometry_arena.h): the activation's geometry arena by its mapping name ("" for none); the render thread
// opens its own view at the next record.
PyObject *composite_mode_geometry_arena(PyObject *, PyObject *args)
{
    long long handle = 0;
    const char *name = nullptr;
    if (!PyArg_ParseTuple(args, "Ls", &handle, &name))
        return nullptr;
    srpss_core::ModeSource *source = modeOf(handle);
    if (!source)
        return nullptr;
    source->setGeometryArena(QByteArray(name));
    compositeOf(handle)->update();
    Py_RETURN_NONE;
}

// ---------------------------------------------------------------- compute passes (N3.3, D16)

// A storage image's size ([w, h] or [w, h, d]) with no new program (the image is made again at the next record).
PyObject *composite_mode_image_size(PyObject *, PyObject *args)
{
    long long handle = 0;
    const char *name = nullptr;
    PyObject *size = nullptr;
    if (!PyArg_ParseTuple(args, "LsO", &handle, &name, &size))
        return nullptr;
    srpss_core::ModeSource *source = modeOf(handle);
    if (!source)
        return nullptr;
    QList<int> values;
    if (!intsArgument(size, &values, "an image's size"))
        return nullptr;
    if (values.size() != 2 && values.size() != 3) {
        PyErr_SetString(PyExc_ValueError, "an image's size is (w, h) or (w, h, d)");
        return nullptr;
    }
    const int sides[3] = { values.at(0), values.at(1), values.size() == 3 ? values.at(2) : 1 };
    QString error;
    if (!source->setImageSize(QByteArray(name), sides, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    compositeOf(handle)->update();
    Py_RETURN_NONE;
}

// N3.9 (ABI 58): a display move's capture of every storage buffer at the next record (the item is asked for a frame).
PyObject *composite_mode_storage_capture(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::ModeSource *source = modeOf(handle);
    if (!source)
        return nullptr;
    source->requestStorageCapture();
    compositeOf(handle)->update();
    Py_RETURN_NONE;
}

// N3.9 (ABI 58): the capture's state, "none" (none asked, carried away, or no storage held), "pending" or "landed".
PyObject *composite_mode_storage_capture_state(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::ModeSource *source = modeOf(handle);
    if (!source)
        return nullptr;
    return pyStr(source->storageCaptureState());
}

// N3.9 (ABI 58): the move's carry. The source's landed capture becomes the target's seed (the bytes stay in the core:
// nothing is copied through Python); a source of None, or nothing landed, withdraws the target's seed. Returns the
// buffers handed over.
PyObject *composite_mode_storage_carry(PyObject *, PyObject *args)
{
    PyObject *sourceHandle = nullptr;
    long long target = 0;
    if (!PyArg_ParseTuple(args, "OL", &sourceHandle, &target))
        return nullptr;
    srpss_core::ModeSource *into = modeOf(target);
    if (!into)
        return nullptr;
    if (sourceHandle == Py_None) {
        into->withdrawStorageSeed();
        return PyLong_FromLong(0);
    }
    const long long handle = PyLong_AsLongLong(sourceHandle);
    if (handle == -1 && PyErr_Occurred())
        return nullptr;
    srpss_core::ModeSource *from = modeOf(handle);
    if (!from)
        return nullptr;
    if (from == into) {
        PyErr_SetString(PyExc_ValueError, "a storage carry needs two composites");
        return nullptr;
    }
    const int buffers = from->carryStorageTo(into);
    if (buffers > 0)
        compositeOf(target)->update();
    return PyLong_FromLong(buffers);
}

// ABI 99: the shaders of a program about to be given, unpacked here, on the caller's thread and without Python's lock
// (mode_program.h ShadersAhead).
PyObject *mode_shaders_ahead(PyObject *, PyObject *args)
{
    PyObject *packs = nullptr;
    QList<QByteArray> bytes;
    if (!PyArg_ParseTuple(args, "O", &packs) || !packsArgument(packs, &bytes))
        return nullptr;
    int unpacked = 0;
    Py_BEGIN_ALLOW_THREADS
    unpacked = srpss_core::ShadersAhead::unpack(bytes);
    Py_END_ALLOW_THREADS
    return Py_BuildValue("(in)", unpacked, Py_ssize_t(srpss_core::ShadersAhead::size()));
}

// ---------------------------------------------------------------- the packet reader (N2.3: D1, D2, the transport rule)

PyObject *frame_schemas(PyObject *, PyObject *)
{
    namespace fa = srpss_core::frame_abi;
    QJsonObject o;
    o.insert(QStringLiteral("abi_version"), int(fa::kAbiVersion));
    o.insert(QStringLiteral("mapping_prefix"), QLatin1String(fa::kMappingPrefix));
    QJsonObject modes;
    for (const fa::ModeCode &mode : fa::kModeCodes)
        modes.insert(QLatin1String(mode.modeId), double(mode.code));
    o.insert(QStringLiteral("mode_codes"), modes);
    QJsonArray schemas;
    static const char *kinds[] = { "u32", "f64", "f64x4", "f32" };
    static const char *checks[] = { "", "at_most", "boolean", "enum" };
    for (const fa::Schema &schema : fa::kSchemas) {
        QJsonObject s;
        s.insert(QStringLiteral("schema_id"), double(schema.schemaId));
        s.insert(QStringLiteral("mode_id"), QLatin1String(schema.modeId));
        s.insert(QStringLiteral("mode_code"), double(schema.modeCode));
        s.insert(QStringLiteral("version"), double(schema.version));
        s.insert(QStringLiteral("record_bytes"), double(schema.recordBytes));
        s.insert(QStringLiteral("fingerprint"), QLatin1String(schema.fingerprint));
        QJsonArray fields;
        for (quint32 i = 0; i < schema.fieldCount; ++i) {
            const fa::Field &f = schema.fields[i];
            fields.append(QJsonArray { QLatin1String(f.name), QLatin1String(kinds[int(f.kind)]), double(f.count),
                                       double(f.offset), QLatin1String(checks[int(f.check)]), double(f.limit) });
        }
        s.insert(QStringLiteral("fields"), fields);
        QJsonArray order;
        for (quint32 i = 0; i < schema.checkCount; ++i)
            order.append(double(schema.checkOrder[i]));
        s.insert(QStringLiteral("check_order"), order);
        schemas.append(s);
    }
    o.insert(QStringLiteral("schemas"), schemas);
    return pyJson(o);
}

// ---------------------------------------------------------------- the backdrop pyramid (N5.7b, backdrop.h)

PyObject *backdrop_create(PyObject *, PyObject *args)
{
    unsigned long long address = 0;
    int parked = 0;
    if (!PyArg_ParseTuple(args, "K|p", &address, &parked))
        return nullptr;
    auto *parent = qobject_cast<QQuickItem *>(reinterpret_cast<QObject *>(static_cast<quintptr>(address)));
    if (!address || !parent) {
        PyErr_SetString(PyExc_TypeError, "a backdrop is placed in a QQuickItem: pass its address");
        return nullptr;
    }
    auto *item = new srpss_core::BackdropItem(parent); // owned by its parent item (QObject parent) and deletable here
    if (parked)
        item->setParked(true);
    const qint64 handle = backdrops().next++;
    backdrops().live.insert(handle, QPointer<srpss_core::BackdropItem>(item));
    // GUI thread, as every delete of a QQuickItem; backdrop_destroy takes the entry first, so this finds none then.
    QObject::connect(item, &QObject::destroyed, [handle]() { backdrops().live.remove(handle); });
    // The item's address, for the Python face's wrapper (shiboken6.wrapInstance as a QQuickItem: QML binds it as a
    // card's backdrop, MaterialSurface's texture provider).
    return Py_BuildValue("(LK)", handle, static_cast<unsigned long long>(quintptr(item)));
}

PyObject *backdrop_set(PyObject *, PyObject *args)
{
    long long handle = 0;
    const char *config = "";
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "Ls#", &handle, &config, &length))
        return nullptr;
    srpss_core::BackdropItem *item = backdropOf(handle);
    if (!item)
        return nullptr;
    QJsonParseError parse;
    const QJsonDocument document = QJsonDocument::fromJson(QByteArray(config, qsizetype(length)), &parse);
    if (parse.error != QJsonParseError::NoError || !document.isObject()) {
        PyErr_SetString(PyExc_ValueError, "the backdrop's configuration is a JSON object");
        return nullptr;
    }
    const QJsonObject o = document.object();
    for (auto it = o.constBegin(); it != o.constEnd(); ++it) {
        if (it.key() != QLatin1String("parked") && it.key() != QLatin1String("dimming")) {
            PyErr_Format(PyExc_ValueError, "unknown backdrop option '%s' (parked, dimming)",
                         it.key().toUtf8().constData());
            return nullptr;
        }
    }
    if (o.contains(QStringLiteral("dimming"))) {
        const double dimming = o.value(QStringLiteral("dimming")).toDouble(-1.0);
        if (!(dimming >= 0.0 && dimming <= 1.0)) {
            PyErr_SetString(PyExc_ValueError, "dimming is 0 to 1");
            return nullptr;
        }
        item->setDimming(dimming);
    }
    if (o.contains(QStringLiteral("parked"))) {
        const QJsonValue parked = o.value(QStringLiteral("parked"));
        if (!parked.isBool()) {
            PyErr_SetString(PyExc_ValueError, "parked is true or false");
            return nullptr;
        }
        item->setParked(parked.toBool());
    }
    Py_RETURN_NONE;
}

PyObject *backdrop_build(PyObject *, PyObject *args)
{
    long long handle = 0;
    int readback = 0;
    if (!PyArg_ParseTuple(args, "L|p", &handle, &readback))
        return nullptr;
    srpss_core::BackdropItem *item = backdropOf(handle);
    if (!item)
        return nullptr;
    if (readback)
        item->requestReadback();
    else
        item->requestBuild();
    Py_RETURN_NONE;
}

PyObject *backdrop_state(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::BackdropItem *item = backdropOf(handle);
    if (!item)
        return nullptr;
    return pyJson(item->stateJson());
}

PyObject *backdrop_destroy(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    if (!backdropWasIssued(handle)) {
        PyErr_Format(PyExc_KeyError, "no backdrop %lld (never created)", handle);
        return nullptr;
    }
    // False: the item is gone already (destroyed, or deleted with its parent item, which took its entry).
    QPointer<srpss_core::BackdropItem> item = backdrops().live.take(handle);
    const bool deleted = !item.isNull();
    delete item.data(); // GUI thread: Qt Quick releases its node (and the pyramid) on the render thread at the next sync
    return PyBool_FromLong(deleted ? 1 : 0);
}

// ------------------------------------------------- a title bar of our own over Windows' real styles (window_frame.h)

PyObject *window_frame_attach(PyObject *, PyObject *args)
{
    unsigned long long address = 0;
    double grip = 0.0;
    double corner = 0.0;
    if (!PyArg_ParseTuple(args, "Kdd", &address, &grip, &corner))
        return nullptr;
    auto *window = qobject_cast<QWindow *>(reinterpret_cast<QObject *>(static_cast<quintptr>(address)));
    if (!window) {
        PyErr_SetString(PyExc_TypeError, "a frame is put on a QWindow");
        return nullptr;
    }
    QString error;
    const qint64 handle = srpss_core::attachWindowFrame(window, grip, corner, &error);
    return handle ? PyLong_FromLongLong(handle) : runtimeError(error);
}

PyObject *window_frame_button(PyObject *, PyObject *args)
{
    long long handle = 0;
    unsigned long long address = 0;
    if (!PyArg_ParseTuple(args, "LK", &handle, &address))
        return nullptr;
    auto *button = address
        ? qobject_cast<QQuickItem *>(reinterpret_cast<QObject *>(static_cast<quintptr>(address))) : nullptr;
    if (address && !button) {
        PyErr_SetString(PyExc_TypeError, "the maximise button is a QQuickItem");
        return nullptr;
    }
    return PyBool_FromLong(srpss_core::setWindowFrameButton(handle, button));
}

PyObject *window_frame_sizable(PyObject *, PyObject *args)
{
    long long handle = 0;
    int sizable = 1;
    if (!PyArg_ParseTuple(args, "Lp", &handle, &sizable))
        return nullptr;
    return PyBool_FromLong(srpss_core::setWindowFrameSizable(handle, sizable != 0));
}

PyObject *window_frame_detach(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    return PyBool_FromLong(srpss_core::detachWindowFrame(handle));
}

PyMethodDef methods[] = {
    { "runtime_info", runtime_info, METH_NOARGS,
      "() -> dict: version, ABI, the compiled and running Qt, the compiler, the loaded Qt and MSVC runtime DLLs." },
    { "vulkan_instance_create", vulkan_instance_create, METH_VARARGS,
      "(validation=False) -> JSON str: the process's Vulkan instance (D6); validation only in a harness." },
    { "vulkan_instance_destroy", vulkan_instance_destroy, METH_NOARGS,
      "() -> JSON str: destroys it after every device; the steps and the validation messages per phase." },
    { "vulkan_keep_window_devices", vulkan_keep_window_devices, METH_VARARGS,
      "(most) -> JSON str: up to `most` devices of closed windows rest for the next windows instead of being destroyed "
      "(0, the default: none, those resting destroyed); most, resting, kept_total, taken_total. GUI thread." },
    { "host_attach", host_attach, METH_VARARGS,
      "(kind 'window', quick_window_address) | ('hidden', 0, width, height, threaded=True, dpr=1.0, timestamps=False) "
      "-> int handle: a host with its frame driver attached (D5.1, D5.2); a hidden host's size is device pixels; "
      "timestamps: its QRhi times whole frames (EnableTimestamps)." },
    { "host_set_dpr", host_set_dpr, METH_VARARGS,
      "(handle, dpr) -> None: the hidden host renders its device pixels at this device pixel ratio." },
    { "host_read", host_read, METH_VARARGS,
      "(handle, deadline_s=60) -> dict: the hidden host renders one frame and reads Qt Quick's target back (raw rows, "
      "size, y_up_in_framebuffer, frame); a frame past its deadline wedges the host (RuntimeError naming its step)." },
    { "host_state", host_state, METH_VARARGS, "(handle) -> JSON str: the host and its frame drivers." },
    { "host_set_content", host_set_content, METH_VARARGS,
      "(handle, quick_item_address) -> None: the hidden host renders this item (0: none)." },
    { "host_frames", host_frames, METH_VARARGS,
      "(handle, count=1, deadline_s=60) -> None: the hidden host renders frames, each within its deadline: one past it "
      "wedges the host (RuntimeError naming the frame's step; every later call but close and state refuses; close "
      "leaks the render thread, window, render control and device that frame holds)." },
    { "host_close", host_close, METH_VARARGS,
      "(handle) -> JSON str: detaches; a hidden host also tears down its window and device." },
    { "host_gpu_timer", host_gpu_timer, METH_VARARGS,
      "(handle, config_json) -> None: the GPU timer on or off from the next frame (enabled; keep_when_off and "
      "wait_for_results are negative controls)." },
    { "host_phase_stamps", host_phase_stamps, METH_VARARGS,
      "(handle, on): ABI 81, the window's frame phases stamped in C++ on the render thread from now on (or no longer)." },
    { "host_take_phase_stamps", host_take_phase_stamps, METH_VARARGS,
      "(handle) -> ([(phase, cycle, ns), ...], dropped): the phase stamps since the last call, oldest first (phase: "
      "phase_stamps.h FramePhase; ns: monotonic_ns's clock)." },
    { "host_work_counts", host_work_counts, METH_VARARGS,
      "(handle) -> (frames, last, total, [(kind, label, frames, last, total), ...]): ABI 94, what the core recorded in "
      "the window's frames (frame_work.h FrameWork::Count's order): how many had work, the last of them, all "
      "of them, and the share of each surface (content, background) and backdrop on it now." },
    { "monotonic_ns", monotonic_ns, METH_NOARGS,
      "() -> int: the clock the phase stamps use, the one time.perf_counter_ns reads." },
    { "host_gpu_samples", host_gpu_samples, METH_VARARGS,
      "(handle) -> list of (kind, frame, read_at, nanoseconds, pass, part): the timer's results read since the last "
      "call (pass, part: a ScenePass figure's unit, N5.2h; -1, 0 otherwise)." },
    { "composite_create", composite_create, METH_VARARGS,
      "(parent_quick_item_address) -> int handle: a composite item (D5.2) in that item, its surface drawn by the "
      "window's frame driver." },
    { "composite_set", composite_set, METH_VARARGS,
      "(handle, config_json) -> None: rect, coverage ({rect, radius} or null), quarters, pattern, visible, opacity; "
      "missing keys keep their values." },
    { "composite_state", composite_state, METH_VARARGS,
      "(handle) -> JSON str: the item's configuration, its node's last sync and draws, its surface." },
    { "composite_destroy", composite_destroy, METH_VARARGS,
      "(handle) -> bool: deletes the item (False when its parent deleted it first)." },
    { "composite_update", composite_update, METH_VARARGS,
      "(handle) -> None: asks Qt for a frame of the item (a wake's present request)." },
    { "composite_label", composite_label, METH_VARARGS,
      "(handle, label) -> None: ABI 92, what the app calls whatever it hands the item from here on (a mode, a preset, a "
      "transition): take_pipeline_notes tells the pipelines it draws with under this name, the ones that stood before "
      "among them. Given just before the settings, the program or the fields it names." },
    { "composite_spectrum_bind", composite_spectrum_bind, METH_VARARGS,
      "(handle, mapping_name, reader_config_json='') -> None: the item draws Spectrum from this frame stream, read at "
      "its sync on the render thread (the previous stream retires); ValueError for a mapping that is not a frame "
      "buffer." },
    { "composite_spectrum_unbind", composite_spectrum_unbind, METH_VARARGS,
      "(handle) -> None: the stream retires at once; the render thread releases it at the next sync." },
    { "composite_spectrum_present", composite_spectrum_present, METH_VARARGS,
      "(handle, presentation_json) -> None: the card as shown (rendering/native/spectrum.py spectrum_presentation)." },
    { "composite_spectrum_program", composite_spectrum_program, METH_VARARGS,
      "(handle, qsb_bytes | None) -> None: the fragment pack (tools/regen_qrc.py --shaders; None: the compiled-in "
      "copy, a harness control); ValueError when it does not load or holds no SpectrumDraw." },
    { "composite_spectrum_settings", composite_spectrum_settings, METH_VARARGS,
      "(handle, settings_json) -> None: the Settings- and card-derived members by name; ValueError on an unknown name, "
      "a wrong size or a per-frame member." },
    { "composite_spectrum_drop", composite_spectrum_drop, METH_VARARGS,
      "(handle) -> None: the drop edge (R-184), applied by the next read." },
    { "composite_spectrum_retire", composite_spectrum_retire, METH_VARARGS,
      "(handle) -> None: the bound stream stores Retiring at once (any thread; D1); unbind releases it." },
    { "composite_mode_bind", composite_mode_bind, METH_VARARGS,
      "(handle, mapping_name, schema_json, reader_config_json='') -> None: the item draws a generic mode (N2.9) from this "
      "frame stream, admitted by the mode's schema (its table, handed over), read at the item's sync on the render "
      "thread; ValueError for a refused schema, a program that cannot draw its records, or a mapping that is not a "
      "frame buffer." },
    { "composite_mode_card", composite_mode_card, METH_VARARGS,
      "(handle, card_json) -> None: the item as shown (rendering/native/mode.py mode_card), which the core's members "
      "read." },
    { "composite_mode_texture", composite_mode_texture, METH_VARARGS,
      "(handle, name, (width, height), pixels_bytes, mips=False, in_frame=False, half_float=False, full_float=False, "
      "red_float=False) -> "
      "None: the item's texture of that name (N4.a): RGBA8 rows top first, tight (ABI 33, half_float: RGBA16F half "
      "floats, 8 bytes a texel; ABI 37, full_float: RGBA32F floats, 16 bytes a texel, no mips; ABI 48, red_float: R32F "
      "floats, 4 bytes a texel, no mips; a linear sampler over either refused where the device does not filter 32-bit "
      "floats), read where they are (ABI 98: from 256 KB on the bytes object is held until its upload has read it, a "
      "smaller one is copied) and uploaded from the next record (mips "
      "generated on the GPU): by the device's job service where it has one (N3.8), else in the frame; in_frame is the "
      "harness control of the in-frame form. ValueError for a bad name, size or byte count, too many textures, or mips "
      "the program samples that it lacks." },
    { "composite_mode_texture_remove", composite_mode_texture_remove, METH_VARARGS,
      "(handle, name) -> None: the texture goes; the render thread releases it at the next record. KeyError when the "
      "item holds no such texture." },
    { "composite_mode_on_lost", composite_mode_on_lost, METH_VARARGS,
      "(handle, callable|None) -> None: N3.8, the owner's lost-texture edge: called on the GUI thread with the list of "
      "names once each is found lost (a node made again, a texture that could not be created)." },
    { "composite_mode_on_ready", composite_mode_on_ready, METH_VARARGS,
      "(handle, callable|None) -> None: ABI 43, the owner's ready edge: called on the GUI thread with the list of the "
      "textures a record committed (their new images drawn from it on), once per committing record." },
    { "composite_mode_field", composite_mode_field, METH_VARARGS,
      "(handle, recipe_json, packs, blocks, pixels=None, (width, height)=(0, 0), in_frame=False, deadline_ms=0) -> None: "
      "ABI 43, the item's field outputs made from a recipe (native/core/src/field_recipe.h): by the device's job "
      "service (the input photo uploaded from `pixels`, RGBA8 of (width, height)) or in the frame over the input's "
      "front; past deadline_ms the job gives way to the in-frame form. ValueError for a refused recipe." },
    { "job_counts", job_counts, METH_NOARGS,
      "() -> JSON str: N3.8, the job services' process-wide counts (services, threads, jobs queued and running, images "
      "held and their bytes, releases pending, wake-ups) and the windows' retiring images." },
    { "job_services_state", job_services_state, METH_VARARGS,
      "(with_log=False) -> JSON str: every device's job service (its QRhi's facts, counts, and the last jobs' times)." },
    { "job_services_wait_idle", job_services_wait_idle, METH_VARARGS,
      "(timeout_ms=5000) -> bool: a harness's wait (GIL released) until every job service has nothing queued, running "
      "or waiting for release." },
    { "take_pipeline_notes", take_pipeline_notes, METH_NOARGS,
      "() -> ([(key, recipe, asker, ms)], [(label, key)]): ABI 92, what came since the last call (pipeline_door.h): the "
      "first pipeline of each key each asker made ('window': a frame waited for it, 'job', 'twin', 'list'), its recipe "
      "as bytes and what it took; and which labels draw with which keys, made for them or not. Each told once." },
    { "pipelines_in_flight", pipelines_in_flight, METH_NOARGS,
      "() -> int: ABI 92, how many pipelines the process makes now, on any thread, the drawing one's among them." },
    { "pipeline_recipe_facts", pipeline_recipe_facts, METH_VARARGS,
      "(recipe) -> JSON str: ABI 92, what a recipe's owner needs of its bytes: key, form, kind, backend, shaders "
      "[{stage, code}] by their names (shader_code_name), capabilities, samples, shading_rate, mesh and task limits; "
      "ValueError with the reason for bytes this core does not read." },
    { "core_shader_names", core_shader_names, METH_NOARGS,
      "() -> JSON str: ABI 92, the core's own shaders, which are in no pack: {file: name}." },
    { "pipeline_head", pipeline_head, METH_VARARGS,
      "(vk_device_handle) -> JSON str: ABI 92, where a list of recipes holds: the card, its driver with the id of its "
      "cache, Qt, the recipes' form ({} for a device the core did not make)." },
    { "prepare_open", prepare_open, METH_VARARGS,
      "(null_backend=False) -> JSON str: ABI 92, a device to compile recipes on in a process without a window "
      "(pipeline_prepare.h; vulkan_instance_create first), and its head (pipeline_head); RuntimeError with the reason. "
      "null_backend (ABI 93, harness): Qt's, which needs no device and asks no driver." },
    { "prepare_recipe", prepare_recipe, METH_VARARGS,
      "((key, recipe, packs)) -> (state, ms, why): ABI 92, one recipe compiled on it: 'made', 'skipped' or 'failed'. "
      "`key`: the recipe's as it was noted, or it is skipped (ABI 93); `packs` hold its shaders, the core finds its own. "
      "RuntimeError where none is open on this thread." },
    { "prepare_close", prepare_close, METH_NOARGS,
      "() -> None: ABI 92, that device destroyed; nothing where none is open." },
    { "recipe_list_submit", recipe_list_submit, METH_VARARGS,
      "([(key, recipe, packs)]) -> (ticket, why): ABI 92, a list (prepare_recipe's entries) for the compile threads of a "
      "running window: compiled while nothing of a content's waits, never on the last free thread. 0 with the reason "
      "where no window can take it." },
    { "recipe_list_state", recipe_list_state, METH_VARARGS,
      "(ticket) -> JSON str: ABI 92, {left, recipes: [{state, ms, why}]} in the list's order: 'waiting', 'running', "
      "'made', 'skipped', 'failed', 'dropped' (its window went); {} for no such ticket." },
    { "recipe_list_drop", recipe_list_drop, METH_VARARGS,
      "(ticket) -> None: ABI 92, whatever has not begun is dropped, and the ticket is given back." },
    { "pipeline_cache_directory", pipeline_cache_directory, METH_VARARGS,
      "(directory=None) -> str: the core's pipeline cache directory for devices made afterwards; a directory (harness "
      "only) replaces it, an empty string restores Qt Quick's own (<CacheLocation>/qtpipelinecache-<abi>)." },
    { "gl_shader_warm", gl_shader_warm, METH_VARARGS,
      "(sets) -> int: GUI thread, OpenGL only: each stage set (a compute pack, a fragment pack drawn by the core's "
      "triangle, or a vertex and a fragment pack) linked on the warmer's own thread and QRhi so Qt's program binary "
      "disk cache holds it before a record creates it; returns the sets queued (each set once a process)." },
    { "composite_content_status", composite_content_status, METH_VARARGS,
      "(handle) -> (draws, failures, refused_run, failing) | None: the item's content health, read without JSON (the "
      "route's failure edge, N29 round 2 M4 and M5): records that drew, build failures, frames refused since the last "
      "drawn one, and whether a build failed with nothing recorded since. None when the item draws no mode." },
    { "composite_trace_identity_enable", composite_trace_identity_enable, METH_VARARGS,
      "(handle, enabled) -> None: opt this stream source into admitted/drawn packet identity tracking (default off); "
      "no frame request, clock or readback. Re-enabling starts with the next admission." },
    { "composite_trace_identity", composite_trace_identity, METH_VARARGS,
      "(handle) -> (draws, bind, valid, sequence, runtime, engine, activation, mode) | None: one coherent successful-"
      "draw stamp, never the latest packet/watermark; None while disabled or without a stream source." },
    { "composite_window_pixels", composite_window_pixels, METH_VARARGS,
      "(handle) -> (width, height) | None: the item's window's framebuffer, from Qt's swapchain or redirect target." },
    { "composite_mode_unbind", composite_mode_unbind, METH_VARARGS,
      "(handle) -> None: the mode's stream retires at once; the render thread releases it at the next sync." },
    { "composite_mode_program", composite_mode_program, METH_VARARGS,
      "(handle, program_json, packs, settings_json=None) -> int: the passes ({\"passes\": [{name, blend, samplers?: "
      "[{name, texture, filter, wrap, mips}]}]}) and one fragment pack each; with settings (else the ones given "
      "before) packed by name; ValueError when refused (an unbound, unknown or doubly bound sampler among the "
      "reasons). Returns the number of the held settings' names and shapes (composite_mode_numbers; 0: none held)." },
    { "composite_mode_settings", composite_mode_settings, METH_VARARGS,
      "(handle, settings_json) -> int: the ModeSettings members by name; ValueError on an unknown name, a wrong size or "
      "an unfilled member. Returns the number of their names and shapes, for composite_mode_numbers." },
    { "composite_mode_numbers", composite_mode_numbers, METH_VARARGS,
      "(handle, shape, doubles) -> bool: ABI 94; new numbers under the held names and shapes (`shape`, as the settings' "
      "own entry returned it): native doubles, the names in order, a list's one after another. Only what changed is "
      "written. False: that is no longer what is held, or no record can be drawn yet; nothing was done and the settings "
      "are given whole. ValueError on a number that does not fit its member; nothing was changed." },
    { "composite_mode_drop", composite_mode_drop, METH_VARARGS,
      "(handle) -> None: the drop edge (R-184), applied by the next read." },
    { "composite_mode_state", composite_mode_state, METH_VARARGS,
      "(handle) -> JSON str: the stream, its schema and reader, the program, the settings, syncs, records and draws." },
    { "composite_mode_retire", composite_mode_retire, METH_VARARGS,
      "(handle) -> None: the mode's stream stores Retiring at once (D1); unbind releases it. The owner's lost-texture "
      "listener goes with it (audit N38 L4; the GUI thread's call)." },
    { "composite_mode_still", composite_mode_still, METH_VARARGS,
      "(handle, still) -> None: N5.7a, the item draws as a still (no stream: its textures, settings and card are its "
      "frame; it records only when what it draws changed). ValueError while a stream is bound or when the program "
      "cannot be drawn so." },
    { "composite_mode_target_size", composite_mode_target_size, METH_VARARGS,
      "(handle, name, (w, h)) -> None: N3.1, an explicit-size scene target's size with no new program (Bubble's "
      "ambient target follows its card). ValueError for a target the program does not declare with an explicit size." },
    { "composite_mode_geometry_arena", composite_mode_geometry_arena, METH_VARARGS,
      "(handle, name) -> None: ABI 42 (D3), the activation's geometry arena by its mapping name ('' for none): "
      "each geometry buffer's key is read from it once and uploaded once (geometry_arena.h)." },
    { "composite_mode_mesh", composite_mode_mesh, METH_VARARGS,
      "(handle, name, declaration_json, vertices_bytes, instances_bytes | None) -> None: N3.2 (D15), an item's mesh "
      "(interleaved f32 records; declaration {\"vertices\": layout, \"instances\"?: layout, \"storage\"?: bool, "
      "\"weld\"?: bool (ABI 82: its different vertices once, drawn by their places)}), copied once and uploaded "
      "once at the next record. ValueError when refused." },
    { "composite_mode_mesh_remove", composite_mode_mesh_remove, METH_VARARGS,
      "(handle, name) -> None: N3.2, the mesh goes (its buffers at the next record). KeyError when there is none." },
    { "composite_mode_image_size", composite_mode_image_size, METH_VARARGS,
      "composite_mode_image_size(handle, name, (w, h[, d])): N3.3, a storage image's size (made again at the next "
      "record)" },
    { "composite_mode_storage_capture", composite_mode_storage_capture, METH_VARARGS,
      "composite_mode_storage_capture(handle): N3.9, a display move's capture of every storage buffer at the next "
      "record" },
    { "composite_mode_storage_capture_state", composite_mode_storage_capture_state, METH_VARARGS,
      "composite_mode_storage_capture_state(handle) -> str: N3.9, the capture's state (none, pending, landed)" },
    { "composite_mode_storage_carry", composite_mode_storage_carry, METH_VARARGS,
      "composite_mode_storage_carry(source | None, target) -> int: N3.9, the source's landed capture as the target's "
      "seed (None withdraws it)" },
    { "upscale_prepare", upscale_prepare, METH_VARARGS,
      "(method='dlss') -> None: the method ('dlss' or 'fsr') initialising on every core device, now and as each is made "
      "(ABI 75, 79; a mode drawing with it)." },
    { "upscale_state", upscale_state, METH_NOARGS,
      "() -> dict: each device's NGX hold and the upscale steps' lifted and evaluated frames (ABI 74); the features made "
      "and the last refused ones, each with its method, sizes and reason (ABI 89)." },
    { "upscale_availability", upscale_availability, METH_VARARGS,
      "(physical_device) -> JSON str: ABI 91; DLSS and FSR on a graphics card the core made a device on (a host's "
      "device names it, physical_device), each {available, why} and pending until the core's probe has answered." },
    { "mode_shaders_ahead", mode_shaders_ahead, METH_VARARGS,
      "(packs) -> (unpacked, held): the shaders of a program about to be given, unpacked on this thread without the "
      "interpreter's lock; a program of an item takes them from there. Held until as many programs took them as asked for "
      "them, or another program's replace them." },
    { "frame_schemas", frame_schemas, METH_NOARGS,
      "() -> JSON str: the frame ABI version, the mode codes and every native schema compiled in (fields, offsets, "
      "range rules, fingerprints)." },
    { "backdrop_create", backdrop_create, METH_VARARGS,
      "(parent_address, parked=False) -> (handle, item_address): a backdrop pyramid's item (a texture provider) in the "
      "QQuickItem at parent_address (N5.7b)." },
    { "backdrop_set", backdrop_set, METH_VARARGS,
      "(handle, json) -> None: {parked: bool (demand 0: every QRhi object goes), dimming: 0 to 1}." },
    { "backdrop_build", backdrop_build, METH_VARARGS,
      "(handle, readback=False) -> None: a build at the next frame (harness), with a readback of every level." },
    { "backdrop_state", backdrop_state, METH_VARARGS,
      "(handle) -> JSON str: parked, dimming, the node's last sync and the pyramid (builds, clears, reason, sizes)." },
    { "backdrop_destroy", backdrop_destroy, METH_VARARGS,
      "(handle) -> bool: deletes the item (its node and pyramid go on the render thread)." },
    { "window_frame_attach", window_frame_attach, METH_VARARGS,
      "(window_address, grip, corner) -> int handle: the hook that lets a window with Windows' real styles draw its own "
      "title bar (window_frame.h); its native window exists and was not shown; grip and corner are logical pixels." },
    { "window_frame_button", window_frame_button, METH_VARARGS,
      "(handle, item_address | 0) -> bool: the item that is its maximise button: told by its properties over and held "
      "and its signal clicked. False when the window is gone." },
    { "window_frame_sizable", window_frame_sizable, METH_VARARGS,
      "(handle, bool) -> bool: whether its edges size it. False when the window is gone." },
    { "window_frame_detach", window_frame_detach, METH_VARARGS,
      "(handle) -> bool: takes the hook off. False when the window is gone." },
    { nullptr, nullptr, 0, nullptr }
};

// The module freed (the interpreter's finalization): the OpenGL warmer's thread joined while the application may still
// be alive (it was stopped already at aboutToQuit or in the application's destructor otherwise: then a no-op).
void moduleFree(void *)
{
    srpss_core::glWarmStop();
}

PyModuleDef moduleDef = {
    PyModuleDef_HEAD_INIT, "_srpss_native_core",
    "SRPSS native core: the product's native QRhi module (imported only by rendering.native).", -1, methods,
    nullptr, nullptr, nullptr, moduleFree
};

} // namespace

PyMODINIT_FUNC PyInit__srpss_native_core(void)
{
    // The exact-Qt import guard: QRhi carries limited compatibility guarantees,
    // so refuse to run against any Qt other than the exact one this module was compiled for.
    if (std::strcmp(qVersion(), QT_VERSION_STR) != 0) {
        PyErr_Format(PyExc_ImportError, "_srpss_native_core was built for Qt %s but the process runs Qt %s",
                     QT_VERSION_STR, qVersion());
        return nullptr;
    }
    PyObject *module = PyModule_Create(&moduleDef);
    if (!module)
        return nullptr;
    // The checks' entries: the module holds them all (module_harness.h).
    if (PyModule_AddFunctions(module, srpss_module::kHarnessMethods) < 0
        || PyModule_AddFunctions(module, srpss_module::kHarnessReaderMethods) < 0
        || PyModule_AddFunctions(module, srpss_module::kHarnessSwitchMethods) < 0
        || PyModule_AddFunctions(module, srpss_module::kHarnessWindowMethods) < 0) {
        Py_DECREF(module);
        return nullptr;
    }
    if (PyModule_AddIntConstant(module, "ABI", SRPSS_NATIVE_CORE_ABI) < 0
        || PyModule_AddStringConstant(module, "QT_VERSION", QT_VERSION_STR) < 0
        || PyModule_AddStringConstant(module, "__version__", SRPSS_NATIVE_CORE_VERSION) < 0) {
        Py_DECREF(module);
        return nullptr;
    }
    return module;
}
