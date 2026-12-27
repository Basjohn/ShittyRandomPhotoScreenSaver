// The SRPSS native core (D5.7): the product's CPython extension module (stable ABI, abi3). It links the same Qt DLLs
// PySide6 ships and talks to PySide6 objects only through raw pointers from shiboken6.getCppPointer(), so no
// shiboken-generated binding is needed (the P1 spike's binding approach, Native_Core_P1_Spike.md).
//
// Its one Python importer is rendering/native/ (loader.py and hosts.py), which checks what runtime_info() reports (the
// Qt versions, the ABI, the MSVC runtime the process loaded) and fails in one place with one reason. N2.2: the host
// adapter (host_adapter.h: the Qt Quick window host and the hidden host) and the frame driver behind it
// (frame_driver.h), the module's Vulkan instance and devices (vulkan_context.h), and the probe pass a harness switches
// on (probe_pass.h). N2.4: the composite, a scene-graph texture node carrying the card's coverage (composite.h), and
// the surfaces the frame driver records for it (surfaces.h). N2.6: the per-pass GPU timer in the frame driver
// (gpu_timer.h) and its known-cost pass (load_pass.h). N2.3: the packet reader, the core's one consuming reader of a
// Visualizer frame stream (packet_reader.h), with the frame ABI and the native schemas generated from the Python modules
// (frame_abi_generated.h). N2.5: Spectrum on a composite (spectrum.h), its stream read by a packet reader at the
// item's sync on the render thread. The product's one caller of the module is the backend owner,
// rendering.quick.bootstrap (N2.7), on the Vulkan rehearsal path and for its one kept hidden host; the native Spectrum
// is reached from the harnesses until the port's rules pass (D10).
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
#include "mesh_shader_pass.h"
#include "mode_content.h"
#include "mode_schema.h"
#include "packet_reader.h"
#include "pipeline_cache.h"
#include "pipeline_door.h"
#include "pipeline_prepare.h"
#include "pipeline_recipe.h"
#include "post_stages.h"
#include "process_counters.h"
#include "rhi_owned.h"
#include "scene_targets.h"
#include "spectrum.h"
#include "surfaces.h"
#include "vulkan_context.h"
#include "upscalers.h"
#include <QtGui/QVulkanInstance>

#include <QtCore/QCoreApplication>
#include <QtCore/QHash>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>
#include <QtCore/QMutex>
#include <QtCore/QObject>
#include <QtCore/QPointer>
#include <QtCore/QString>
#include <QtCore/QStringList>
#include <QtCore/QtGlobal>
#include <QtGui/QColor>
#include <QtQuick/QQuickItem>

#include <cmath>
#include <cstring>
#include <iterator>
#include <memory>
#include <new>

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

namespace {

void put(PyObject *dict, const char *key, PyObject *value)
{
    if (!value)
        return;
    PyDict_SetItemString(dict, key, value);
    Py_DECREF(value);
}

PyObject *pyStr(const QString &s)
{
    const QByteArray u = s.toUtf8();
    return PyUnicode_FromStringAndSize(u.constData(), u.size());
}

PyObject *pyJson(const QByteArray &json)
{
    return PyUnicode_FromStringAndSize(json.constData(), json.size());
}

PyObject *pyJson(const QJsonObject &object)
{
    return pyJson(QJsonDocument(object).toJson(QJsonDocument::Compact));
}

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

PyObject *process_counters(PyObject *, PyObject *)
{
    return pyJson(srpss_core::processCountersJson());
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

PyObject *vulkan_set_phase(PyObject *, PyObject *args)
{
    const char *phase = nullptr;
    if (!PyArg_ParseTuple(args, "s", &phase))
        return nullptr;
    srpss_core::vulkanSetPhase(QString::fromUtf8(phase));
    Py_RETURN_NONE;
}

// ---------------------------------------------------------------- the host adapter (D5.1) and the frame driver (D5.2)

struct Hosts
{
    qint64 next = 1;
    QHash<qint64, std::shared_ptr<srpss_core::Host>> live;
};

// Never destroyed (README.md, "Module state"): a host still open at the process's end would close there, waiting for a
// render thread that is gone already.
Hosts &hosts()
{
    static Hosts &h = *new Hosts;
    return h;
}

srpss_core::Host *hostOf(long long handle)
{
    srpss_core::Host *host = hosts().live.value(handle).get();
    if (!host)
        PyErr_Format(PyExc_KeyError, "no host %lld (closed, or never created)", handle);
    return host;
}

srpss_core::HiddenHost *hiddenOf(long long handle)
{
    srpss_core::Host *host = hostOf(handle);
    if (!host)
        return nullptr;
    auto *hidden = dynamic_cast<srpss_core::HiddenHost *>(host);
    if (!hidden)
        PyErr_Format(PyExc_TypeError, "host %lld is not a hidden host", handle);
    return hidden;
}

PyObject *runtimeError(const QString &error)
{
    PyErr_SetString(PyExc_RuntimeError, error.toUtf8().constData());
    return nullptr;
}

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

PyObject *host_reattach(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::Host *host = hostOf(handle);
    if (!host)
        return nullptr;
    QString error;
    bool ok = false;
    Py_BEGIN_ALLOW_THREADS
    ok = host->attach(&error);
    Py_END_ALLOW_THREADS
    if (!ok)
        return runtimeError(error);
    Py_RETURN_NONE;
}

PyObject *host_detach(PyObject *, PyObject *args)
{
    long long handle = 0;
    int atFrameEdge = 0;
    if (!PyArg_ParseTuple(args, "L|p", &handle, &atFrameEdge))
        return nullptr;
    srpss_core::Host *host = hostOf(handle);
    if (!host)
        return nullptr;
    auto *hidden = dynamic_cast<srpss_core::HiddenHost *>(host);
    QString error;
    bool ok = false;
    Py_BEGIN_ALLOW_THREADS // the hidden host waits for its render thread
    // N3.6: at the frame edge is how a window host always releases; on a hidden host it is the harness's in-frame path.
    ok = (atFrameEdge && hidden) ? hidden->detachAtFrameEdge(&error) : host->detach(&error);
    Py_END_ALLOW_THREADS
    if (!ok)
        return runtimeError(error);
    Py_RETURN_NONE;
}

PyObject *raw_vulkan_counts(PyObject *, PyObject *)
{
    return pyJson(srpss_core::rawVulkanCountsJson());
}

PyObject *mesh_shader_counts(PyObject *, PyObject *)
{
    return pyJson(srpss_core::meshShaderCountsJson());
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

PyObject *host_invalidate_scene_graph(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::HiddenHost *host = hiddenOf(handle);
    if (!host)
        return nullptr;
    QString error;
    bool ok = false;
    Py_BEGIN_ALLOW_THREADS
    ok = host->invalidateSceneGraph(&error);
    Py_END_ALLOW_THREADS
    if (!ok)
        return runtimeError(error);
    Py_RETURN_NONE;
}

PyObject *host_force_device_lost(PyObject *, PyObject *args)
{
    long long handle = 0;
    int swapDevice = 1;
    if (!PyArg_ParseTuple(args, "L|p", &handle, &swapDevice))
        return nullptr;
    srpss_core::HiddenHost *host = hiddenOf(handle);
    if (!host)
        return nullptr;
    QString error;
    if (!host->forceDeviceLoss(swapDevice != 0, &error))
        return runtimeError(error);
    Py_RETURN_NONE;
}

PyObject *host_inject_device_lost(PyObject *, PyObject *args)
{
    long long handle = 0;
    int sticky = 0;
    if (!PyArg_ParseTuple(args, "L|p", &handle, &sticky))
        return nullptr;
    srpss_core::Host *host = hostOf(handle);
    if (!host)
        return nullptr;
    QString error;
    bool ok = false;
    // ABI 50 (N3.6 audit 11 M1 and M2 on Qt's threaded loop): a window host's device too, met by Qt's render loop.
    if (auto *hidden = dynamic_cast<srpss_core::HiddenHost *>(host))
        ok = hidden->injectDeviceLoss(sticky != 0, &error);
    else if (auto *window = dynamic_cast<srpss_core::WindowHost *>(host))
        ok = window->injectDeviceLoss(sticky != 0, &error);
    else
        error = QStringLiteral("host %1 takes no injected loss").arg(handle);
    if (!ok)
        return runtimeError(error);
    Py_RETURN_NONE;
}

PyObject *vulkan_device_create_failures(PyObject *, PyObject *args)
{
    int count = -1;
    if (!PyArg_ParseTuple(args, "|i", &count))
        return nullptr;
    if (count >= 0)
        srpss_core::setDeviceCreateFailures(count);
    QJsonObject o = srpss_core::deviceCreateFailuresJson();
    o.insert(QStringLiteral("submit_loss"), srpss_core::submitLossJson());
    return pyJson(o);
}

PyObject *vulkan_extension_list_failures(PyObject *, PyObject *args)
{
    int failures = -1;
    int incomplete = -1;
    if (!PyArg_ParseTuple(args, "|ii", &failures, &incomplete))
        return nullptr;
    srpss_core::setExtensionListFailures(failures, incomplete);
    return pyJson(srpss_core::extensionListFailuresJson());
}

PyObject *rhi_owned_counts(PyObject *, PyObject *)
{
    QJsonObject o;
    o.insert(QStringLiteral("live_total"), srpss_core::rhiOwnedLiveTotal());
    return pyJson(o);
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

PyObject *host_probe(PyObject *, PyObject *args)
{
    long long handle = 0;
    const char *config = "";
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "L|s#", &handle, &config, &length))
        return nullptr;
    srpss_core::Host *host = hostOf(handle);
    if (!host)
        return nullptr;
    QString error;
    if (length == 0) {
        if (!host->setProbe(nullptr, &error))
            return runtimeError(error);
        Py_RETURN_NONE;
    }
    srpss_core::ProbeConfig parsed;
    if (!srpss_core::ProbeConfig::fromJson(QByteArray(config, qsizetype(length)), &parsed, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    if (!host->setProbe(&parsed, &error))
        return runtimeError(error);
    Py_RETURN_NONE;
}

PyObject *host_probe_readback(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::Host *host = hostOf(handle);
    if (!host)
        return nullptr;
    QString error;
    if (!host->requestReadback(&error))
        return runtimeError(error);
    Py_RETURN_NONE;
}

PyObject *host_probe_result(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::Host *host = hostOf(handle);
    if (!host)
        return nullptr;
    QJsonObject facts;
    QByteArray rgba;
    int width = 0;
    int height = 0;
    qint64 frame = -1;
    if (!host->takeProbeResult(&facts, &rgba, &width, &height, &frame))
        Py_RETURN_NONE;
    PyObject *d = PyDict_New();
    put(d, "facts", pyJson(facts));
    put(d, "rgba", PyBytes_FromStringAndSize(rgba.constData(), Py_ssize_t(rgba.size())));
    put(d, "width", PyLong_FromLong(width));
    put(d, "height", PyLong_FromLong(height));
    put(d, "frame", PyLong_FromLongLong(frame));
    return d;
}

// ---------------------------------------------------------------- the GPU timer (N2.6) and its known-cost pass

PyObject *host_load(PyObject *, PyObject *args)
{
    long long handle = 0;
    const char *config = "";
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "L|s#", &handle, &config, &length))
        return nullptr;
    srpss_core::Host *host = hostOf(handle);
    if (!host)
        return nullptr;
    QString error;
    if (length == 0) {
        if (!host->setLoad(nullptr, &error))
            return runtimeError(error);
        Py_RETURN_NONE;
    }
    srpss_core::LoadConfig parsed;
    if (!srpss_core::LoadConfig::fromJson(QByteArray(config, qsizetype(length)), &parsed, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    if (!host->setLoad(&parsed, &error))
        return runtimeError(error);
    Py_RETURN_NONE;
}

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

PyObject *gpu_timer_live(PyObject *, PyObject *)
{
    return pyJson(srpss_core::GpuTimer::liveJson());
}

PyObject *live_hosts(PyObject *, PyObject *)
{
    return PyLong_FromLongLong(hosts().live.size());
}

// ---------------------------------------------------------------- the composite (D5.2, N2.4)

// The live items by handle. An item leaves the table when it is destroyed, by composite_destroy or with its parent item
// (its QObject::destroyed): an item deleted with its parent (a scene's root retired without the owner's destroy) left a
// null entry behind for the rest of the process before, and composite_live's "handles" never returned to 0. Handles are
// never reused (``next`` only grows), so a handle below ``next`` and not in the table is a gone item, never a stranger.
// The table is never destroyed: an item's destroyed signal may come during the process's exit, after the statics.
struct Composites
{
    qint64 next = 1;
    QHash<qint64, QPointer<srpss_core::CompositeItem>> live;
};

Composites &composites()
{
    static Composites *c = new Composites;
    return *c;
}

bool compositeWasIssued(long long handle)
{
    return handle > 0 && handle < composites().next;
}

srpss_core::CompositeItem *compositeOf(long long handle)
{
    srpss_core::CompositeItem *item = composites().live.value(handle).data();
    if (item)
        return item;
    if (compositeWasIssued(handle))
        PyErr_Format(PyExc_RuntimeError, "composite %lld was destroyed, or deleted with its parent item", handle);
    else
        PyErr_Format(PyExc_KeyError, "no composite %lld (never created)", handle);
    return nullptr;
}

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

int backdropHandleCount();

PyObject *composite_live(PyObject *, PyObject *)
{
    QJsonObject o;
    o.insert(QStringLiteral("items"), srpss_core::CompositeItem::liveItems());
    o.insert(QStringLiteral("surfaces"), srpss_core::Surface::liveSurfaces());
    o.insert(QStringLiteral("surface_resources"), srpss_core::Surface::liveResourcesTotal());
    o.insert(QStringLiteral("handles"), int(composites().live.size()));
    o.insert(QStringLiteral("spectrum_sources"), srpss_core::SpectrumSource::liveSources());
    o.insert(QStringLiteral("spectrum_resources"), srpss_core::spectrumContentObjects());
    o.insert(QStringLiteral("mode_sources"), srpss_core::ModeSource::liveSources());
    o.insert(QStringLiteral("mode_resources"), srpss_core::modeContentObjects());
    // N4.a: the items' textures (QRhiTextures and their bytes), the core's copies not yet uploaded, the uploads done.
    const srpss_core::ModeTextureCounts textures = srpss_core::modeTextureCounts();
    o.insert(QStringLiteral("mode_textures"), textures.textures);
    o.insert(QStringLiteral("mode_texture_bytes"), double(textures.textureBytes));
    o.insert(QStringLiteral("mode_texture_images"), textures.images);
    o.insert(QStringLiteral("mode_texture_image_bytes"), double(textures.imageBytes));
    o.insert(QStringLiteral("mode_texture_uploads"), double(textures.uploads));
    o.insert(QStringLiteral("mode_texture_chains"), double(textures.chains)); // ABI 35: the box kernel's item chains
    // N5.2h: the mode surfaces' clears at a record's first surface run (or its only clear): by the pass's own clear, or
    // by the full-triangle clearing draw (the control surface_clear_draw).
    o.insert(QStringLiteral("mode_surface_pass_clears"), double(textures.surfacePassClears));
    o.insert(QStringLiteral("mode_surface_draw_clears"), double(textures.surfaceDrawClears));
    // N5.2h: the scene targets' first runs, cleared by the pass's own clear or by their clearing draw (what
    // scenePassClearColour refuses; the control scene_clear_draw).
    o.insert(QStringLiteral("mode_scene_pass_clears"), double(textures.scenePassClears));
    o.insert(QStringLiteral("mode_scene_draw_clears"), double(textures.sceneDrawClears));
    // N5.7b: the backdrop items, their pyramids and the pyramids' QRhi objects, and the builds recorded.
    const srpss_core::BackdropCounts backdrops = srpss_core::backdropCounts();
    o.insert(QStringLiteral("backdrop_items"), backdrops.items);
    o.insert(QStringLiteral("backdrop_pyramids"), backdrops.pyramids);
    o.insert(QStringLiteral("backdrop_resources"), backdrops.resources);
    o.insert(QStringLiteral("backdrop_builds"), double(backdrops.builds));
    o.insert(QStringLiteral("backdrop_handles"), backdropHandleCount());
    // N3.1: the scene targets holding objects, their textures and bytes (every sample), the allocations and steps made,
    // and the harness's readbacks QRhi has not completed.
    const srpss_core::SceneTargetCounts scenes = srpss_core::sceneTargetCounts();
    o.insert(QStringLiteral("scene_targets"), scenes.targets);
    o.insert(QStringLiteral("scene_target_textures"), scenes.textures);
    o.insert(QStringLiteral("scene_target_bytes"), double(scenes.bytes));
    o.insert(QStringLiteral("scene_target_allocations"), double(scenes.allocations));
    o.insert(QStringLiteral("scene_target_steps"), double(scenes.steps));
    o.insert(QStringLiteral("scene_target_readbacks"), scenes.readbacksPending);
    o.insert(QStringLiteral("scene_target_depth_primes"), double(scenes.depthPrimes));
    o.insert(QStringLiteral("scene_target_resolve_primes"), double(scenes.resolvePrimes));
    o.insert(QStringLiteral("scene_target_nearest_resolves"), double(scenes.nearestResolves));
    o.insert(QStringLiteral("scene_target_resolves_spared"), double(scenes.resolvesSpared)); // ABI 82
    o.insert(QStringLiteral("scene_target_mips"), double(scenes.generatedMips)); // ABI 33: self-mipped chains made
    o.insert(QStringLiteral("scene_cube_face_runs"), double(scenes.cubeFaceRuns));        // ABI 42 (N5.6)
    o.insert(QStringLiteral("scene_cube_prefilters"), double(scenes.cubePrefilters));
    o.insert(QStringLiteral("scene_cube_level_copies"), double(scenes.cubeLevelCopies));
    // N3.2 (D15): the meshes (resident buffers, bytes, the core's copies, uploads), the streams and arenas (buffers,
    // bytes, writes), every buffer created (the no-allocation proof), and the indirect and batched draws recorded.
    const srpss_core::MeshBufferCounts mb = srpss_core::meshBufferCounts();
    o.insert(QStringLiteral("mesh_buffers_meshes"), mb.meshes);
    o.insert(QStringLiteral("mesh_buffers_mesh_bytes"), double(mb.meshBytes));
    o.insert(QStringLiteral("mesh_buffers_mesh_images"), mb.meshImages);
    o.insert(QStringLiteral("mesh_buffers_mesh_image_bytes"), double(mb.meshImageBytes));
    o.insert(QStringLiteral("mesh_buffers_mesh_uploads"), double(mb.meshUploads));
    o.insert(QStringLiteral("mesh_buffers_streams"), mb.streams);
    o.insert(QStringLiteral("mesh_buffers_stream_bytes"), double(mb.streamBytes));
    o.insert(QStringLiteral("mesh_buffers_stream_writes"), double(mb.streamWrites));
    o.insert(QStringLiteral("mesh_buffers_stream_bytes_written"), double(mb.streamBytesWritten));
    o.insert(QStringLiteral("mesh_buffers_arenas"), mb.arenas);
    o.insert(QStringLiteral("mesh_buffers_arena_bytes"), double(mb.arenaBytes));
    o.insert(QStringLiteral("mesh_buffers_arena_writes"), double(mb.arenaWrites));
    o.insert(QStringLiteral("mesh_buffers_buffers_created"), double(mb.buffersCreated));
    o.insert(QStringLiteral("mesh_buffers_indirect_draws"), double(mb.indirectDraws));
    o.insert(QStringLiteral("mesh_buffers_batched_indirect"), double(mb.batchedIndirect));
    o.insert(QStringLiteral("mesh_buffers_batched_loop"), double(mb.batchedLoop));
    o.insert(QStringLiteral("mesh_buffers_records_timed"), double(mb.recordsTimed));
    o.insert(QStringLiteral("mesh_buffers_record_ns"), double(mb.recordNs));
    o.insert(QStringLiteral("mesh_buffers_stream_write_ns"), double(mb.streamWriteNs));
    o.insert(QStringLiteral("mesh_buffers_pack_ns"), double(mb.packNs));
    o.insert(QStringLiteral("mesh_buffers_pack_values_ns"), double(mb.packValuesNs));
    o.insert(QStringLiteral("mesh_buffers_draws_refused"), double(mb.drawsRefused)); // audit 4 H2, M1
    o.insert(QStringLiteral("mode_entries_skipped"), double(mb.entriesSkipped));   // ABI 42 (N5.6)
    o.insert(QStringLiteral("mode_persistent_runs_kept"), double(mb.persistentKept));       // ABI 60 (8.W)
    o.insert(QStringLiteral("mode_empty_runs"), double(mb.emptyRuns));                      // ABI 82
    o.insert(QStringLiteral("mode_persistent_runs_redrawn"), double(mb.persistentRedrawn)); // ABI 60
    // N3.3 (D16): the storage (resident buffers and images, bytes), the dispatches and compute passes recorded, the
    // entries a drawn record did not dispatch, the edge kernels, every object created (flat at rest), the states found
    // lost and the harness's readbacks in flight.
    const srpss_core::ComputeCounts cc = srpss_core::computeCounts();
    o.insert(QStringLiteral("compute_buffers"), cc.buffers);
    o.insert(QStringLiteral("compute_buffer_bytes"), double(cc.bufferBytes));
    o.insert(QStringLiteral("compute_images"), cc.images);
    o.insert(QStringLiteral("compute_image_bytes"), double(cc.imageBytes));
    o.insert(QStringLiteral("compute_dispatches"), double(cc.dispatches));
    o.insert(QStringLiteral("compute_passes"), double(cc.computePasses));
    o.insert(QStringLiteral("compute_skipped"), double(cc.skipped));
    o.insert(QStringLiteral("compute_geometry_holds"), double(cc.geometryHolds));   // ABI 46 (N5.6)
    o.insert(QStringLiteral("compute_clears"), double(cc.clears));
    o.insert(QStringLiteral("compute_copies"), double(cc.copies));
    o.insert(QStringLiteral("compute_image_zero_uploads"), double(cc.imageZeroUploads));
    o.insert(QStringLiteral("compute_objects_created"), double(cc.objectsCreated));
    o.insert(QStringLiteral("compute_states_lost"), double(cc.statesLost));
    o.insert(QStringLiteral("compute_readbacks"), cc.readbacksPending);
    // ABI 42 (D3): the geometry residencies (one key a family at rest, two during a swap, zero after teardown), the
    // uploads (one a key), the keys failed (each logged once), the residencies released, the records that waited
    // with no key resident, and the arenas mapped with their reads found and torn.
    o.insert(QStringLiteral("geometry_resident"), cc.geometryResident);
    o.insert(QStringLiteral("geometry_uploads"), double(cc.geometryUploads));
    o.insert(QStringLiteral("geometry_failed"), double(cc.geometryFailed));
    o.insert(QStringLiteral("geometry_released"), double(cc.geometryReleased));
    o.insert(QStringLiteral("geometry_waits"), double(cc.geometryWaits));
    o.insert(QStringLiteral("geometry_arenas"), srpss_core::GeometryArena::liveArenas());
    o.insert(QStringLiteral("geometry_reads_found"), double(srpss_core::GeometryArena::readsFound()));
    o.insert(QStringLiteral("geometry_reads_torn"), double(srpss_core::GeometryArena::readsTorn()));
    // ABI 42 (N5.6): the check entry's one-shot readbacks (about 1 KB once per program build: flat over a steady
    // minute), their bytes, and the reports taken (each once, never waited on).
    o.insert(QStringLiteral("check_readbacks"), double(cc.checkReadbacks));
    o.insert(QStringLiteral("check_readback_bytes"), double(cc.checkReadbackBytes));
    o.insert(QStringLiteral("check_reports"), double(cc.checkReports));
    // N3.4 (D17): the stages' objects (bloom chains, defocus read levels, their textures, bytes and pipelines), every
    // object a stage made (flat at rest), the records of each stage, the generated mips, the transparency fallbacks
    // noted and what the skipped-release control left behind.
    const srpss_core::StageCounts sc = srpss_core::stageCounts();
    o.insert(QStringLiteral("stage_bloom_chains"), sc.bloomChains);
    o.insert(QStringLiteral("stage_defocus_steps"), sc.defocusSteps);
    o.insert(QStringLiteral("stage_textures"), sc.textures);
    o.insert(QStringLiteral("stage_bytes"), double(sc.bytes));
    o.insert(QStringLiteral("stage_pipelines"), sc.pipelines);
    o.insert(QStringLiteral("stage_build_failures"), double(sc.buildFailures));
    o.insert(QStringLiteral("stage_rebind_failures"), double(sc.rebindFailures));
    o.insert(QStringLiteral("stage_objects_created"), double(sc.objectsCreated));
    o.insert(QStringLiteral("stage_bloom_records"), double(sc.bloomRecords));
    o.insert(QStringLiteral("stage_defocus_records"), double(sc.defocusRecords));
    o.insert(QStringLiteral("stage_transparency_resolves"), double(sc.transparencyResolves));
    o.insert(QStringLiteral("stage_generated_mips"), double(sc.generatedMips));
    o.insert(QStringLiteral("stage_environments"), sc.environments);                   // N5.2c
    o.insert(QStringLiteral("stage_environment_copies"), double(sc.environmentCopies));
    o.insert(QStringLiteral("stage_fallbacks"), double(sc.fallbacks));
    o.insert(QStringLiteral("stage_left_behind"), sc.leftBehind);
    o.insert(QStringLiteral("stage_records_timed"), double(sc.recordsTimed));
    o.insert(QStringLiteral("stage_record_ns"), double(sc.recordNs));
    o.insert(QStringLiteral("stage_defocus_timed"), double(sc.defocusTimed));
    o.insert(QStringLiteral("stage_gather_gpu_ns"), double(sc.gatherGpuNs));
    o.insert(QStringLiteral("stage_sprites_gpu_ns"), double(sc.spritesGpuNs));
    o.insert(QStringLiteral("stage_defocus_time_skipped"), double(sc.defocusTimeSkipped));
    o.insert(QStringLiteral("stage_defocus_flushes"), double(sc.defocusFlushes));
    o.insert(QStringLiteral("stage_defocus_external_passes"), double(sc.defocusExternalPasses));
    o.insert(QStringLiteral("stage_defocus_untracked_passes"), double(sc.defocusUntrackedPasses));
    return pyJson(o);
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

// The pack argument: bytes (a .qsb tools/regen_qrc.py --shaders baked) or None (the module's compiled-in copy, the
// harness's negative control only).
bool packArgument(PyObject *object, QByteArray *out)
{
    if (object == Py_None) {
        out->clear();
        return true;
    }
    if (!PyBytes_Check(object)) {
        PyErr_SetString(PyExc_TypeError, "a shader pack is bytes (a .qsb) or None");
        return false;
    }
    // The limited API's function forms (the module builds against it: no PyBytes_AS_STRING / PyBytes_GET_SIZE).
    const char *data = PyBytes_AsString(object);
    const Py_ssize_t size = PyBytes_Size(object);
    if (!data || size < 0)
        return false;                         // the error is set
    *out = QByteArray(data, qsizetype(size));
    return true;
}

bool settingsArgument(const char *json, Py_ssize_t length, QJsonObject *out)
{
    QJsonParseError parse;
    const QJsonDocument document = QJsonDocument::fromJson(QByteArray(json, qsizetype(length)), &parse);
    if (parse.error != QJsonParseError::NoError || !document.isObject()) {
        PyErr_SetString(PyExc_ValueError, "the settings are a JSON object of name -> number or list of numbers");
        return false;
    }
    *out = document.object();
    return true;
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

srpss_core::SpectrumSource *spectrumOf(long long handle)
{
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    srpss_core::SpectrumSource *source = item->spectrum();
    if (!source)
        PyErr_Format(PyExc_RuntimeError, "composite %lld has no Spectrum bound", handle);
    return source;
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

PyObject *slotHeadDict(const srpss_core::SlotHead &head);

PyObject *composite_spectrum_head(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::SpectrumSource *source = spectrumOf(handle);
    if (!source)
        return nullptr;
    srpss_core::SlotHead head;
    if (!source->readHead(&head))
        Py_RETURN_NONE;
    return slotHeadDict(head);
}

PyObject *composite_spectrum_state(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::SpectrumSource *source = spectrumOf(handle);
    if (!source)
        return nullptr;
    return pyJson(source->stateJson());
}

PyObject *composite_spectrum_wait_paused(PyObject *, PyObject *args)
{
    long long handle = 0;
    int timeoutMs = 0;
    if (!PyArg_ParseTuple(args, "Li", &handle, &timeoutMs))
        return nullptr;
    if (!spectrumOf(handle))
        return nullptr;
    // A shared owner for the wait (audit N29 L8): a composite destroyed from another thread meanwhile cannot free the
    // source under it; its last owner may then be this thread, where no read is in progress.
    std::shared_ptr<srpss_core::SpectrumSource> source = compositeOf(handle)->spectrumShared();
    bool paused = false;
    Py_BEGIN_ALLOW_THREADS
    paused = source->waitPaused(timeoutMs);
    Py_END_ALLOW_THREADS
    return PyBool_FromLong(paused ? 1 : 0);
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

PyObject *composite_spectrum_resume(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::SpectrumSource *source = spectrumOf(handle);
    if (!source)
        return nullptr;
    source->resume();
    Py_RETURN_NONE;
}

PyObject *spectrum_block(PyObject *, PyObject *args)
{
    const char *record = nullptr;
    Py_ssize_t recordLength = 0;
    const char *config = "";
    Py_ssize_t length = 0;
    PyObject *pack = nullptr;
    const char *settingsJson = "";
    Py_ssize_t settingsLength = 0;
    if (!PyArg_ParseTuple(args, "y#s#Os#", &record, &recordLength, &config, &length, &pack, &settingsJson,
                          &settingsLength))
        return nullptr;
    srpss_core::SpectrumPresentation presentation;
    QString error;
    if (!srpss_core::SpectrumPresentation::fromJson(QByteArray(config, qsizetype(length)), &presentation, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    QByteArray qsb;
    QJsonObject settings;
    if (!packArgument(pack, &qsb) || !settingsArgument(settingsJson, settingsLength, &settings))
        return nullptr;
    srpss_core::SpectrumProgram program;
    if (!srpss_core::SpectrumProgram::fromPack(qsb, &program, &error) || !program.setSettings(settings, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    QByteArray block;
    srpss_core::SpectrumFacts drawnFacts;
    QString reason;
    const bool drawn = srpss_core::spectrumBlock(QByteArray(record, qsizetype(recordLength)), presentation, program,
                                                 &block, &drawnFacts, &reason);
    QJsonObject facts = drawnFacts.toJson();
    facts.insert(QStringLiteral("reason"), reason);
    PyObject *bytes = nullptr;
    if (drawn) {
        bytes = PyBytes_FromStringAndSize(block.constData(), Py_ssize_t(block.size()));
    } else {
        Py_INCREF(Py_None);
        bytes = Py_None;
    }
    PyObject *result = Py_BuildValue("(NN)", bytes, pyJson(facts));
    return result;
}

PyObject *spectrum_block_layout(PyObject *, PyObject *args)
{
    PyObject *pack = Py_None;
    if (!PyArg_ParseTuple(args, "|O", &pack))
        return nullptr;
    QByteArray qsb;
    if (!packArgument(pack, &qsb))
        return nullptr;
    srpss_core::SpectrumProgram program;
    QString error;
    if (!srpss_core::SpectrumProgram::fromPack(qsb, &program, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    QJsonObject layout = program.layout.toJson();
    QJsonArray frame;
    for (const char *const *name = srpss_core::kSpectrumFrameMembers; *name; ++name)
        frame.append(QString::fromLatin1(*name));
    layout.insert(QStringLiteral("frame_members"), frame);
    return pyJson(layout);
}

// ---------------------------------------------------------------- generic mode content (N2.9)

// The passes' fragment packs: a sequence of bytes, one per declared pass, in order.
bool packsArgument(PyObject *object, QList<QByteArray> *out)
{
    out->clear();
    if (!PySequence_Check(object) || PyBytes_Check(object)) {
        PyErr_SetString(PyExc_TypeError, "the packs are a sequence of bytes (one .qsb per pass, in order)");
        return false;
    }
    const Py_ssize_t count = PySequence_Size(object);
    if (count < 0)
        return false;
    for (Py_ssize_t i = 0; i < count; ++i) {
        PyObject *item = PySequence_GetItem(object, i); // a new reference
        if (!item)
            return false;
        if (!PyBytes_Check(item)) {
            Py_DECREF(item);
            PyErr_SetString(PyExc_TypeError, "each pack is bytes (a .qsb)");
            return false;
        }
        const char *data = PyBytes_AsString(item);
        const Py_ssize_t size = PyBytes_Size(item);
        if (!data || size < 0) {
            Py_DECREF(item);
            return false;
        }
        out->append(QByteArray(data, qsizetype(size)));
        Py_DECREF(item);
    }
    return true;
}

bool programArgument(const char *json, Py_ssize_t length, PyObject *packs, srpss_core::ModeProgram *out,
                     srpss_core::UnpackedShaders *unpacked = nullptr)
{
    QList<QByteArray> bytes;
    if (!packsArgument(packs, &bytes))
        return false;
    QString error;
    if (!srpss_core::ModeProgram::fromJson(QByteArray(json, qsizetype(length)), bytes, out, &error, unpacked)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return false;
    }
    return true;
}

QSharedPointer<const srpss_core::RuntimeSchema> schemaArgument(const char *json, Py_ssize_t length)
{
    QString error;
    QSharedPointer<const srpss_core::RuntimeSchema> schema =
        srpss_core::RuntimeSchema::fromJson(QByteArray(json, qsizetype(length)), &error);
    if (!schema)
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
    return schema;
}

srpss_core::ModeSource *modeOf(long long handle)
{
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    srpss_core::ModeSource *source = item->mode();
    if (!source)
        PyErr_Format(PyExc_RuntimeError, "composite %lld draws no generic mode", handle);
    return source;
}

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

bool cardArgument(const char *json, Py_ssize_t length, srpss_core::ModeCard *out)
{
    QString error;
    if (!srpss_core::ModeCard::fromJson(QByteArray(json, qsizetype(length)), out, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return false;
    }
    return true;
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

// ABI 43: a Python sequence of bytes as a list (false with a TypeError set).
bool bytesList(PyObject *sequence, const char *what, QList<QByteArray> *out)
{
    // The stable ABI (abi3): PySequence_Size and PySequence_GetItem (a new reference each), never the Fast macros.
    const Py_ssize_t count = PySequence_Check(sequence) ? PySequence_Size(sequence) : -1;
    if (count < 0) {
        PyErr_Format(PyExc_TypeError, "%s: a sequence of bytes", what);
        return false;
    }
    for (Py_ssize_t i = 0; i < count; ++i) {
        PyObject *item = PySequence_GetItem(sequence, i);
        if (!item)
            return false;
        if (!PyBytes_Check(item)) {
            Py_DECREF(item);
            PyErr_Format(PyExc_TypeError, "%s: every element is bytes", what);
            return false;
        }
        out->append(QByteArray(PyBytes_AsString(item), qsizetype(PyBytes_Size(item))));
        Py_DECREF(item);
    }
    return true;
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

// ABI 43, GPU-free: a recipe's admission against its packs' reflection, as JSON.
PyObject *field_recipe_check(PyObject *, PyObject *args)
{
    const char *json = "";
    Py_ssize_t length = 0;
    PyObject *packs = nullptr;
    PyObject *blocks = nullptr;
    if (!PyArg_ParseTuple(args, "s#OO", &json, &length, &packs, &blocks))
        return nullptr;
    QList<QByteArray> packList;
    QList<QByteArray> blockList;
    if (!bytesList(packs, "a field recipe's packs", &packList) || !bytesList(blocks, "a field recipe's blocks",
                                                                             &blockList))
        return nullptr;
    const QByteArray out = srpss_core::fieldRecipeCheckJson(QByteArray(json, qsizetype(length)), packList, blockList);
    return PyUnicode_FromStringAndSize(out.constData(), Py_ssize_t(out.size()));
}

PyObject *field_counts(PyObject *, PyObject *)
{
    const QByteArray out = QJsonDocument(srpss_core::fieldCountsJson()).toJson(QJsonDocument::Compact);
    return PyUnicode_FromStringAndSize(out.constData(), Py_ssize_t(out.size()));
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

// Audit N38 M1, GPU-free: a window's frame count with two drivers' edges in one frame (a second host on the window, or
// one detached and not yet released), as WindowSurfaces counts them: frame 1 (two edges), frame 2 (two edges).
PyObject *window_edges_self_test(PyObject *, PyObject *)
{
    srpss_core::WindowSurfaces surfaces;
    QJsonArray edges;
    edges.append(double(surfaces.noteEdge())); // frame 1, the first driver
    edges.append(double(surfaces.noteEdge())); // frame 1, the second driver
    surfaces.frameRendered();                  // the window's afterRendering
    edges.append(double(surfaces.noteEdge())); // frame 2
    edges.append(double(surfaces.noteEdge()));
    surfaces.frameRendered();
    QJsonObject o;
    o.insert(QStringLiteral("edges"), edges);
    o.insert(QStringLiteral("total"), double(surfaces.edges()));
    return pyJson(o);
}

PyObject *job_counts(PyObject *, PyObject *)
{
    return pyJson(jobCountsObject());
}

// R-223, GPU-free: the GPU timer's ring over `frames` edges whose results arrive `lag` edges late (< 0: never), with or
// without abandoning a slot unread for longer than the ring; ABI 91: with Vulkan's fence, and read from any edge.
PyObject *gpu_timer_ring_simulation(PyObject *, PyObject *args)
{
    int ring = 0, frames = 0, lag = 0, abandon = 1, framesInFlight = 0, readEdges = 0;
    if (!PyArg_ParseTuple(args, "iiip|ii", &ring, &frames, &lag, &abandon, &framesInFlight, &readEdges))
        return nullptr;
    const srpss_core::GpuRingSimulation s =
        srpss_core::simulateGpuRing(ring, frames, lag, abandon != 0, framesInFlight, readEdges);
    QJsonObject o;
    o.insert(QStringLiteral("timed"), s.timed);
    o.insert(QStringLiteral("results"), s.results);
    o.insert(QStringLiteral("stale"), s.stale);
    o.insert(QStringLiteral("busy"), s.busy);
    o.insert(QStringLiteral("abandoned"), s.abandoned);
    o.insert(QStringLiteral("ring_frames"), srpss_core::GpuTimer::kRingFrames);
    return pyJson(o);
}

PyObject *content_latch_simulation(PyObject *, PyObject *args)
{
    int recordsPerSecond = 0, seconds = 0;
    double failsFor = -1.0;
    if (!PyArg_ParseTuple(args, "iid", &recordsPerSecond, &seconds, &failsFor))
        return nullptr;
    return pyJson(srpss_core::latchSimulationJson(recordsPerSecond, seconds, failsFor));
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

PyObject *job_service_self_test(PyObject *, PyObject *args)
{
    const char *script = nullptr;
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "s#", &script, &length))
        return nullptr;
    const QByteArray scriptJson(script, qsizetype(length));
    QByteArray result;
    Py_BEGIN_ALLOW_THREADS
    result = srpss_core::jobServiceSelfTestJson(scriptJson);
    Py_END_ALLOW_THREADS
    return pyJson(result);
}

// ---------------------------------------------------------------- N3.6: the core's pipeline cache file

PyObject *pipeline_cache_self_test(PyObject *, PyObject *args)
{
    const char *directory = nullptr;
    if (!PyArg_ParseTuple(args, "s", &directory))
        return nullptr;
    const QString dir = QString::fromUtf8(directory);
    QByteArray result;
    Py_BEGIN_ALLOW_THREADS // its two writer threads replace the file while it reads
    result = srpss_core::pipelineCacheSelfTestJson(dir);
    Py_END_ALLOW_THREADS
    return pyJson(result);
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

PyObject *pipelines_state(PyObject *, PyObject *)
{
    return pyJson(srpss_core::pipelineDoorJson());
}

PyObject *pipeline_salt(PyObject *, PyObject *args)
{
    unsigned int salt = 0;
    if (!PyArg_ParseTuple(args, "I", &salt))
        return nullptr;
    srpss_core::setPipelineSalt(salt);
    Py_RETURN_NONE;
}

PyObject *pipeline_door_self_test(PyObject *, PyObject *args)
{
    unsigned int salt = 0;
    if (!PyArg_ParseTuple(args, "I", &salt))
        return nullptr;
    return pyJson(srpss_core::pipelineDoorSelfTestJson(salt));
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

PyObject *shader_code_name(PyObject *, PyObject *args)
{
    const char *data = nullptr;
    Py_ssize_t size = 0;
    if (!PyArg_ParseTuple(args, "y#", &data, &size))
        return nullptr;
    return pyStr(QString::fromLatin1(srpss_core::packCodeName(QByteArray(data, qsizetype(size))).toHex()));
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

PyObject *gl_shader_warm_state(PyObject *, PyObject *args)
{
    int withLog = 0;
    if (!PyArg_ParseTuple(args, "|p", &withLog))
        return nullptr;
    return pyJson(srpss_core::glWarmStateJson(withLog != 0));
}

PyObject *gl_shader_warm_stop(PyObject *, PyObject *)
{
    bool stopped = false;
    Py_BEGIN_ALLOW_THREADS // the set being linked finishes
    stopped = srpss_core::glWarmStop();
    Py_END_ALLOW_THREADS
    if (!stopped) {
        PyErr_SetString(PyExc_RuntimeError, "gl_shader_warm_stop is called from the GUI thread");
        return nullptr;
    }
    Py_RETURN_NONE;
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

bool intsArgument(PyObject *object, QList<int> *out, const char *what); // defined below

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

// N3.2, harness: the proofs' negative controls (mesh_buffers.h), each process-wide; a key left out keeps its value.
PyObject *mesh_buffer_control(PyObject *, PyObject *args)
{
    const char *json = "";
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "s#", &json, &length))
        return nullptr;
    const QJsonObject o = QJsonDocument::fromJson(QByteArray(json, qsizetype(length))).object();
    static const QStringList keys = { QStringLiteral("hide_draw_parameters"), QStringLiteral("direct_first_instance"),
                                      QStringLiteral("recreate_streams"), QStringLiteral("skip_mesh_release"),
                                      QStringLiteral("instances_past_used"), QStringLiteral("hide_draw_indirect") };
    for (auto it = o.begin(); it != o.end(); ++it) {
        if (!keys.contains(it.key())) {
            PyErr_Format(PyExc_ValueError, "unknown control '%s' (%s)", it.key().toUtf8().constData(),
                         keys.join(QStringLiteral(", ")).toUtf8().constData());
            return nullptr;
        }
    }
    if (o.contains(QStringLiteral("hide_draw_parameters")))
        srpss_core::setHideDrawParameters(o.value(QStringLiteral("hide_draw_parameters")).toBool());
    if (o.contains(QStringLiteral("direct_first_instance")))
        srpss_core::setDirectFirstInstance(quint32(qMax(0, o.value(QStringLiteral("direct_first_instance")).toInt())));
    if (o.contains(QStringLiteral("recreate_streams")))
        srpss_core::setRecreateStreams(o.value(QStringLiteral("recreate_streams")).toBool());
    if (o.contains(QStringLiteral("skip_mesh_release")))
        srpss_core::setSkipMeshRelease(o.value(QStringLiteral("skip_mesh_release")).toBool());
    if (o.contains(QStringLiteral("instances_past_used")))
        srpss_core::setInstancesPastUsed(o.value(QStringLiteral("instances_past_used")).toBool());
    if (o.contains(QStringLiteral("hide_draw_indirect")))                   // ABI 41
        srpss_core::setHideDrawIndirect(o.value(QStringLiteral("hide_draw_indirect")).toBool());
    Py_RETURN_NONE;
}

// GPU-free: D15 point 3's arena layout (offsets, size) for block sizes at an alignment.
PyObject *mesh_buffer_arena_layout(PyObject *, PyObject *args)
{
    PyObject *sizes = nullptr;
    int alignment = 1;
    if (!PyArg_ParseTuple(args, "Oi", &sizes, &alignment))
        return nullptr;
    QList<int> values;
    if (!intsArgument(sizes, &values, "the block sizes"))
        return nullptr;
    QList<quint32> list;
    for (const int v : values)
        list.append(quint32(qMax(0, v)));
    const srpss_core::ArenaLayout layout = srpss_core::arenaLayout(list, alignment);
    PyObject *offsets = PyList_New(Py_ssize_t(layout.offsets.size()));
    if (!offsets)
        return nullptr;
    for (qsizetype k = 0; k < layout.offsets.size(); ++k)
        PyList_SetItem(offsets, Py_ssize_t(k), PyLong_FromUnsignedLong(layout.offsets.at(k)));
    return Py_BuildValue("(Nk)", offsets, (unsigned long)layout.size);
}

// N3.2: a device's facts (the core's Vulkan device's limits and draw features), by its VkDevice handle.
PyObject *vulkan_device_facts(PyObject *, PyObject *args)
{
    unsigned long long device = 0;
    if (!PyArg_ParseTuple(args, "K", &device))
        return nullptr;
    return pyJson(srpss_core::vulkanDeviceFacts(quint64(device)));
}

// The upscalers (19 Dec; upscalers.h): on a device the core created (its VkDevice handle), whether DLSS and FSR are
// built in and available, NGX's and FFX's runtimes looked for in module_dir (the module's own folder).
PyObject *upscaler_facts(PyObject *, PyObject *args)
{
    unsigned long long device = 0;
    const char *moduleDir = "";
    if (!PyArg_ParseTuple(args, "Ks", &device, &moduleDir))
        return nullptr;
    const QJsonObject facts = srpss_core::vulkanDeviceFacts(quint64(device));
    const quint64 physical = facts.value(QStringLiteral("physical_device_handle")).toString().toULongLong();
    QVulkanInstance *instance = srpss_core::processVulkanInstance();
    if (!instance || !physical || !device) {
        return pyJson(QJsonObject { { QStringLiteral("error"),
                                      QStringLiteral("no Vulkan device of the core's with that handle") } });
    }
    return pyJson(srpss_core::upscalerFacts(
        quint64(reinterpret_cast<quintptr>(instance->vkInstance())), physical, quint64(device),
        reinterpret_cast<void *>(instance->getInstanceProcAddr("vkGetInstanceProcAddr")),
        reinterpret_cast<void *>(instance->getInstanceProcAddr("vkGetDeviceProcAddr")),
        QString::fromUtf8(moduleDir)));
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

// ABI 89, harness: the upscale step's rule alone (scene_upscale.h UpscaleRule), no GPU and no device.
PyObject *upscale_steps(PyObject *, PyObject *args)
{
    const char *json = "";
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "s#", &json, &length))
        return nullptr;
    const QJsonDocument document = QJsonDocument::fromJson(QByteArray(json, qsizetype(length)));
    if (!document.isArray()) {
        PyErr_SetString(PyExc_ValueError, "upscale_steps: a JSON list of records");
        return nullptr;
    }
    return pyJson(QJsonDocument(srpss_core::upscaleSteps(document.array())).toJson(QJsonDocument::Compact));
}

// The upscalers' GPU bench (19 Dec; upscalers.h): on a core device (its VkDevice handle), every built-in upscaler at
// every quality mode upscaling synthetic inputs to width x height, the evaluate GPU-timed over `frames` evaluations.
// On the device's job queue when it has one (index 1 of Qt's family), else Qt's: a harness on an idle hidden host.
PyObject *upscaler_benchmark(PyObject *, PyObject *args)
{
    unsigned long long device = 0;
    int width = 3840;
    int height = 2160;
    int frames = 96;
    const char *model = "";
    if (!PyArg_ParseTuple(args, "K|iiis", &device, &width, &height, &frames, &model))
        return nullptr;
    if (model[0] && (model[0] < 'a' || model[0] > 'z' || model[1])) {
        PyErr_SetString(PyExc_ValueError, "upscaler_benchmark: the model is a letter, a to z");
        return nullptr;
    }
    const QJsonObject facts = srpss_core::vulkanDeviceFacts(quint64(device));
    const quint64 physical = facts.value(QStringLiteral("physical_device_handle")).toString().toULongLong();
    const auto family = quint32(facts.value(QStringLiteral("queue_family")).toInt(-1));
    const int queues = facts.value(QStringLiteral("queue_count")).toInt(1);
    QVulkanInstance *instance = srpss_core::processVulkanInstance();
    if (!instance || !physical || !device || !facts.contains(QStringLiteral("queue_family"))) {
        return pyJson(QJsonObject { { QStringLiteral("error"),
                                      QStringLiteral("no Vulkan device of the core's with that handle") } });
    }
    const quint64 vkInstance = quint64(reinterpret_cast<quintptr>(instance->vkInstance()));
    void *gipa = reinterpret_cast<void *>(instance->getInstanceProcAddr("vkGetInstanceProcAddr"));
    void *gdpa = reinterpret_cast<void *>(instance->getInstanceProcAddr("vkGetDeviceProcAddr"));
    QJsonObject result;
    Py_BEGIN_ALLOW_THREADS
    result = srpss_core::upscalerBenchmark(vkInstance, physical, quint64(device), gipa, gdpa, family,
                                           queues > 1 ? 1u : 0u, width, height, frames,
                                           model[0] ? model[0] - 'a' + 1 : 0);
    Py_END_ALLOW_THREADS
    return pyJson(result);
}

PyObject *mode_core_members(PyObject *, PyObject *)
{
    QJsonArray rows;
    for (int i = 0; i < srpss_core::kModeCoreMemberCount; ++i) {
        const srpss_core::ModeCoreMember &member = srpss_core::kModeCoreMembers[i];
        rows.append(QJsonArray { QLatin1String(member.name), member.components, member.fromCard });
    }
    QJsonObject o;
    o.insert(QStringLiteral("members"), rows);
    return pyJson(o);
}

PyObject *mode_core_values(PyObject *, PyObject *args)
{
    const char *name = nullptr;
    const char *cardJson = nullptr;
    Py_ssize_t cardLength = 0;
    int targetWidth = 0;
    int targetHeight = 0;
    if (!PyArg_ParseTuple(args, "ss#(ii)", &name, &cardJson, &cardLength, &targetWidth, &targetHeight))
        return nullptr;
    srpss_core::ModeCard card;
    if (!cardArgument(cardJson, cardLength, &card))
        return nullptr;
    double values[16];
    int count = 0;
    if (!srpss_core::modeCoreValues(QByteArray(name), card, QSize(targetWidth, targetHeight), values, &count)) {
        PyErr_Format(PyExc_KeyError, "'%s' is not a core member the core fills", name);
        return nullptr;
    }
    PyObject *list = PyList_New(count);
    if (!list)
        return nullptr;
    for (int i = 0; i < count; ++i)
        PyList_SetItem(list, i, PyFloat_FromDouble(values[i]));
    return list;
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

PyObject *composite_mode_head(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::ModeSource *source = modeOf(handle);
    if (!source)
        return nullptr;
    srpss_core::SlotHead head;
    if (!source->readHead(&head))
        Py_RETURN_NONE;
    return slotHeadDict(head);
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

// Explicit per-mode diagnostic policy only: the next normal record owns preparation and drawing. No frame request.
PyObject *composite_mode_diagnostic_warm_all(PyObject *, PyObject *args)
{
    long long handle = 0;
    int enabled = 0;
    if (!PyArg_ParseTuple(args, "Lp", &handle, &enabled))
        return nullptr;
    srpss_core::ModeSource *source = modeOf(handle);
    if (!source)
        return nullptr;
    source->setDiagnosticWarmAll(enabled != 0);
    Py_RETURN_NONE;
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

// Harness: a readback of every scene target's readable texture at the next record.
PyObject *composite_mode_target_read(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::ModeSource *source = modeOf(handle);
    if (!source)
        return nullptr;
    source->requestTargetRead();
    compositeOf(handle)->update();
    Py_RETURN_NONE;
}

// Harness: the readback's pixels once QRhi completed it (None before), each {"name", "size", "content", "format",
// "samples", "level", "data"} (rows in the texture's memory order: the image's top first).
PyObject *composite_mode_target_pixels(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::ModeSource *source = modeOf(handle);
    if (!source)
        return nullptr;
    QList<srpss_core::SceneTargetPixels> pixels;
    if (!source->takeTargetPixels(&pixels))
        Py_RETURN_NONE;
    PyObject *list = PyList_New(0);
    if (!list)
        return nullptr;
    for (const srpss_core::SceneTargetPixels &p : pixels) {
        PyObject *d = PyDict_New();
        if (!d) {
            Py_DECREF(list);
            return nullptr;
        }
        put(d, "name", pyStr(p.name));
        put(d, "size", Py_BuildValue("(ii)", p.size.width(), p.size.height()));
        put(d, "content", Py_BuildValue("(ii)", p.content.width(), p.content.height()));
        put(d, "format", pyStr(p.format));
        put(d, "samples", PyLong_FromLong(p.samples));
        put(d, "level", PyLong_FromLong(p.level)); // N3.4: a mipped target's level ("<name>@<level>" past 0)
        put(d, "data", PyBytes_FromStringAndSize(p.data.constData(), Py_ssize_t(p.data.size())));
        if (PyList_Append(list, d) < 0) {
            Py_DECREF(d);
            Py_DECREF(list);
            return nullptr;
        }
        Py_DECREF(d);
    }
    return list;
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

// Harness: a readback of every storage buffer and image at the next record (it dispatches nothing).
PyObject *composite_mode_storage_read(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::ModeSource *source = modeOf(handle);
    if (!source)
        return nullptr;
    source->requestStorageRead();
    compositeOf(handle)->update();
    Py_RETURN_NONE;
}

// Harness: the storage readback once QRhi completed it (None before), each {"name", "kind", "format", "size", "data"}
// (a buffer's bytes; an image's texels as stored, rows top first, slices in order).
PyObject *composite_mode_storage_data(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::ModeSource *source = modeOf(handle);
    if (!source)
        return nullptr;
    QList<srpss_core::StoragePixels> items;
    if (!source->takeStoragePixels(&items))
        Py_RETURN_NONE;
    PyObject *list = PyList_New(0);
    if (!list)
        return nullptr;
    for (const srpss_core::StoragePixels &p : items) {
        PyObject *d = PyDict_New();
        if (!d) {
            Py_DECREF(list);
            return nullptr;
        }
        put(d, "name", pyStr(p.name));
        put(d, "kind", pyStr(p.kind));
        put(d, "format", pyStr(p.format));
        put(d, "size", Py_BuildValue("(iii)", p.size[0], p.size[1], p.size[2]));
        put(d, "data", PyBytes_FromStringAndSize(p.data.constData(), Py_ssize_t(p.data.size())));
        if (PyList_Append(list, d) < 0) {
            Py_DECREF(d);
            Py_DECREF(list);
            return nullptr;
        }
        Py_DECREF(d);
    }
    return list;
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

// N3.3, harness: the proofs' negative controls (compute_passes.h), each process-wide; a key left out keeps its value.
PyObject *compute_control(PyObject *, PyObject *args)
{
    const char *json = "";
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "s#", &json, &length))
        return nullptr;
    const QJsonObject o = QJsonDocument::fromJson(QByteArray(json, qsizetype(length))).object();
    static const QStringList keys = { QStringLiteral("write_as_read"), QStringLiteral("single_pass"),
                                      QStringLiteral("trigger_every_record"), QStringLiteral("skip_storage_release"),
                                      QStringLiteral("no_float32_linear") }; // ABI 33: the faked device
    for (auto it = o.begin(); it != o.end(); ++it) {
        if (!keys.contains(it.key())) {
            PyErr_Format(PyExc_ValueError, "unknown control '%s' (%s)", it.key().toUtf8().constData(),
                         keys.join(QStringLiteral(", ")).toUtf8().constData());
            return nullptr;
        }
    }
    if (o.contains(QStringLiteral("write_as_read")))
        srpss_core::setComputeWriteAsRead(o.value(QStringLiteral("write_as_read")).toBool());
    if (o.contains(QStringLiteral("single_pass")))
        srpss_core::setComputeSinglePass(o.value(QStringLiteral("single_pass")).toBool());
    if (o.contains(QStringLiteral("trigger_every_record")))
        srpss_core::setComputeTriggerEveryRecord(o.value(QStringLiteral("trigger_every_record")).toBool());
    if (o.contains(QStringLiteral("skip_storage_release")))
        srpss_core::setSkipStorageRelease(o.value(QStringLiteral("skip_storage_release")).toBool());
    if (o.contains(QStringLiteral("no_float32_linear")))
        srpss_core::setComputeNoFloat32Linear(o.value(QStringLiteral("no_float32_linear")).toBool());
    Py_RETURN_NONE;
}

// A sequence of ints (the limited API's calls only).
bool intsArgument(PyObject *object, QList<int> *out, const char *what)
{
    if (!PySequence_Check(object)) {
        PyErr_Format(PyExc_TypeError, "%s are a sequence of ints", what);
        return false;
    }
    const Py_ssize_t n = PySequence_Size(object);
    if (n < 0)
        return false;
    for (Py_ssize_t i = 0; i < n; ++i) {
        PyObject *item = PySequence_GetItem(object, i); // a new reference
        if (!item)
            return false;
        const long value = PyLong_AsLong(item);
        Py_DECREF(item);
        if (value == -1 && PyErr_Occurred())
            return false;
        out->append(int(value));
    }
    return true;
}

// Harness: the clamp's control (D14 point 7's negative control): sample counts taken out of every device's set.
PyObject *scene_target_control(PyObject *, PyObject *args)
{
    const char *name = nullptr;
    int value = 0;
    if (!PyArg_ParseTuple(args, "si", &name, &value))
        return nullptr;
    if (!srpss_core::setSceneTargetControl(QByteArray(name), value)) {
        PyErr_SetString(PyExc_ValueError, "unknown scene-target control or invalid value");
        return nullptr;
    }
    Py_RETURN_NONE;
}

PyObject *scene_sample_counts_control(PyObject *, PyObject *args)
{
    PyObject *removed = nullptr;
    if (!PyArg_ParseTuple(args, "O", &removed))
        return nullptr;
    QList<int> counts;
    if (!intsArgument(removed, &counts, "the removed sample counts"))
        return nullptr;
    srpss_core::setRemovedSampleCounts(counts);
    Py_RETURN_NONE;
}

// Harness: rule C for depth switched off (its negative control under synchronisation validation), or on again.
PyObject *scene_depth_prime_control(PyObject *, PyObject *args)
{
    int skip = 0;
    if (!PyArg_ParseTuple(args, "p", &skip))
        return nullptr;
    srpss_core::setSkipDepthPrime(skip != 0);
    Py_RETURN_NONE;
}

// Harness: the resolves' prime before each run switched off (audit 2, H1: its negative control under synchronisation
// validation), or on again.
PyObject *scene_resolve_prime_control(PyObject *, PyObject *args)
{
    int skip = 0;
    if (!PyArg_ParseTuple(args, "p", &skip))
        return nullptr;
    srpss_core::setSkipResolvePrime(skip != 0);
    Py_RETURN_NONE;
}

// Harness: the nearest resolve's negative control (sample 0 instead of the minimum), read when a content builds.
PyObject *scene_nearest_first_sample_control(PyObject *, PyObject *args)
{
    int firstOnly = 0;
    if (!PyArg_ParseTuple(args, "p", &firstOnly))
        return nullptr;
    srpss_core::setNearestFirstSample(firstOnly != 0);
    Py_RETURN_NONE;
}

// Harness: N3.4's (D17) negative controls by name, each on or off; False for an unknown name.
PyObject *stage_control(PyObject *, PyObject *args)
{
    const char *name = nullptr;
    PyObject *argument = nullptr;
    if (!PyArg_ParseTuple(args, "sO", &name, &argument))
        return nullptr;
    const QByteArray control(name);
    if (control == "fail_allocation" || control == "fail_build") {
        if (!PyLong_Check(argument) || PyBool_Check(argument)) {
            PyErr_Format(PyExc_TypeError, "%s requires an integer attempt (0: off)", name);
            return nullptr;
        }
        const long attempt = PyLong_AsLong(argument);
        if (attempt == -1 && PyErr_Occurred())
            return nullptr;
        const int limit = control == "fail_allocation" ? srpss_core::kMaxStageAllocationAttempts
                                                       : srpss_core::kMaxStageBuildAttempts;
        if (attempt < 0 || attempt > limit) {
            PyErr_Format(PyExc_ValueError, "%s attempt must be between 0 and %d", name, limit);
            return nullptr;
        }
        if (control == "fail_allocation")
            srpss_core::setStageAllocationFailure(int(attempt));
        else
            srpss_core::setStageBuildFailure(int(attempt));
        Py_RETURN_TRUE;
    }
    if (control == "skip_scene_passes") {     // the waste audit: the named passes draw nothing (an empty list: off)
        // The stable ABI: PySequence_Size and PySequence_GetItem (a new reference each), never the Fast macros.
        const Py_ssize_t count = PySequence_Check(argument) ? PySequence_Size(argument) : -1;
        if (count < 0) {
            if (!PyErr_Occurred())
                PyErr_SetString(PyExc_TypeError, "skip_scene_passes takes a sequence of pass names");
            return nullptr;
        }
        QList<QByteArray> passes;
        for (Py_ssize_t i = 0; i < count; ++i) {
            PyObject *item = PySequence_GetItem(argument, i);
            PyObject *bytes = item && PyUnicode_Check(item) ? PyUnicode_AsUTF8String(item) : nullptr;
            Py_XDECREF(item);
            char *text = nullptr;
            Py_ssize_t length = 0;
            if (!bytes || PyBytes_AsStringAndSize(bytes, &text, &length) < 0) {
                Py_XDECREF(bytes);
                if (!PyErr_Occurred())
                    PyErr_SetString(PyExc_TypeError, "skip_scene_passes takes a sequence of pass names");
                return nullptr;
            }
            passes.append(QByteArray(text, qsizetype(length)));
            Py_DECREF(bytes);
        }
        srpss_core::setSkippedScenePasses(passes);
        Py_RETURN_TRUE;
    }
    const int on = PyObject_IsTrue(argument); // preserve every existing boolean control's truth/error semantics
    if (on < 0)
        return nullptr;
    const bool value = on != 0;
    if (control == "skip_blend_gate")
        srpss_core::setSkipBlendGate(value);
    else if (control == "blend_formats_missing")
        srpss_core::setBlendFormatsMissing(value);
    else if (control == "sample_shading_missing")
        srpss_core::setSampleShadingMissing(value);
    else if (control == "transparency_first_sample")
        srpss_core::setTransparencyFirstSample(value);
    else if (control == "skip_bloom_prime")
        srpss_core::setSkipBloomPrime(value);
    else if (control == "bloom_same_texture")
        srpss_core::setBloomSameTexture(value);
    else if (control == "bloom_at_target_origin")
        srpss_core::setBloomAtTargetOrigin(value);
    else if (control == "scene_frame_surface")
        srpss_core::setSceneFrameSurface(value);
    else if (control == "card_triangle")
        srpss_core::setCardTriangle(value);
    else if (control == "surface_clear_draw")
        srpss_core::setSurfaceClearDraw(value);
    else if (control == "scene_clear_draw")
        srpss_core::setSceneClearDraw(value);
    else if (control == "time_scene_passes")      // N5.2h: a record's units timed one by one (gpu_timer.h)
        srpss_core::setTimeScenePasses(value);
    else if (control == "time_scene_run_parts")   // N5.2h: a scene run's opening, passes and resolves apart
        srpss_core::setTimeSceneRunParts(value);
    else if (control == "count_scene_passes")     // the waste audit: a unit's fragments and samples (Vulkan)
        srpss_core::setCountScenePasses(value);
    else if (control == "split_scene_runs")       // the waste audit: every pass a run of its own
        srpss_core::setSplitSceneRuns(value);
    else if (control == "skip_stage_release")
        srpss_core::setSkipStageRelease(value);
    else if (control == "device_without_independent_blend")
        srpss_core::setDeviceWithoutIndependentBlend(value);
    else if (control == "device_without_mesh_shader") // ABI 50 (D6 / N6.7 readiness): the extension treated as absent
        srpss_core::setDeviceWithoutMeshShader(value);
    else if (control == "device_without_upscaler_extensions") // ABI 98: as a driver older than what NGX asks for
        srpss_core::setDeviceWithoutUpscalerExtensions(value);
    else if (control == "skip_mesh_reads_ready")  // ABI 98: no barrier before what a run's mesh stages read
        srpss_core::setSkipMeshReadsReady(value);
    else if (control == "device_with_one_graphics_queue") // ABI 88: as AMD's and Intel's drivers usually offer
        srpss_core::setDeviceWithOneGraphicsQueue(value);
    else if (control == "skip_read_chain")
        srpss_core::setSkipReadChain(value);
    else if (control == "upscale_wait_ready")     // ABI 74 (P3): a request waits for NGX (a take's deterministic frames)
        srpss_core::setUpscaleWaitReady(value);
    else if (control == "upscale_lift_only")      // ABI 74 (P3): DLSS treated as unavailable (the lift's proof)
        srpss_core::setUpscaleLiftOnly(value);
    else if (control == "upscale_refuse_feature") // ABI 89: no feature and no context is made (the refusal's proof)
        srpss_core::setUpscaleRefuseFeature(value);
    else if (control == "time_defocus_draws")
        srpss_core::setTimeDefocusDraws(value);
    else if (control == "flush_defocus_draws")
        srpss_core::setFlushDefocusDraws(value);
    else if (control == "flush_defocus_before_gather")
        srpss_core::setFlushDefocusBoundary(0, value);
    else if (control == "flush_defocus_between_draws")
        srpss_core::setFlushDefocusBoundary(1, value);
    else if (control == "flush_defocus_after_sprites")
        srpss_core::setFlushDefocusBoundary(2, value);
    else if (control == "declare_defocus_external")
        srpss_core::setDeclareDefocusExternal(value);
    else if (control == "disable_defocus_compute_tracking")
        srpss_core::setDisableDefocusComputeTracking(value);
    else if (control == "skip_defocus_sprites")   // harness (19 Dec): the defocus cost split
        srpss_core::setSkipDefocusSprites(value);
    else if (control == "defocus_sprites_no_fill") // harness (19 Dec): sprites' vertices without their fill
        srpss_core::setDefocusSpritesNoFill(value);
    else if (control == "defocus_sprites_uncull") // harness (19 Dec): the sprites' instanced draw, no cull
        srpss_core::setDefocusSpritesUncull(value);
    else if (control == "resolve_every_run")    // harness (21 Dec): every run resolves all that is read (the A/B)
        srpss_core::setResolveEveryRun(value);
    else if (control == "defocus_gather_whole") // harness (21 Dec): the gather over the whole frame, no tiles
        srpss_core::setDefocusGatherWhole(value);
    else
        Py_RETURN_FALSE;
    Py_RETURN_TRUE;
}

// GPU-free: D14 point 2's allocation rule, ((w, h), reason) for a current allocation ((0, 0): none) and a needed size.
PyObject *scene_target_next_allocation(PyObject *, PyObject *args)
{
    int cw = 0, ch = 0, nw = 0, nh = 0;
    if (!PyArg_ParseTuple(args, "(ii)(ii)", &cw, &ch, &nw, &nh))
        return nullptr;
    QString reason;
    const QSize next = srpss_core::nextAllocation(QSize(cw, ch), QSize(nw, nh), &reason);
    return Py_BuildValue("((ii)N)", next.width(), next.height(), pyStr(reason));
}

// GPU-free: D14 point 2's content viewport (QRhi's x, y from the framebuffer's bottom-left, w, h).
PyObject *scene_target_viewport(PyObject *, PyObject *args)
{
    int yUp = 0, aw = 0, ah = 0, cw = 0, ch = 0;
    if (!PyArg_ParseTuple(args, "p(ii)(ii)", &yUp, &aw, &ah, &cw, &ch))
        return nullptr;
    const QRect v = srpss_core::contentViewport(yUp != 0, QSize(aw, ah), QSize(cw, ch));
    return Py_BuildValue("(iiii)", v.x(), v.y(), v.width(), v.height());
}

// GPU-free: D14 point 7's clamp.
PyObject *scene_target_clamp(PyObject *, PyObject *args)
{
    PyObject *supported = nullptr;
    int requested = 1;
    if (!PyArg_ParseTuple(args, "Oi", &supported, &requested))
        return nullptr;
    QList<int> counts;
    if (!intsArgument(supported, &counts, "the supported sample counts"))
        return nullptr;
    return PyLong_FromLong(srpss_core::clampSamples(counts, requested));
}

// N5.2h (audit): the pure pass-clear rule (scenePassClearColour, GPU-free) for each scene target a program declares,
// at `samples` (the effective count) or, when it is 0, at each declaration's own request; Vulkan's rule, or OpenGL's.
PyObject *scene_target_pass_clear(PyObject *, PyObject *args)
{
    const char *json = "";
    Py_ssize_t length = 0;
    PyObject *packs = nullptr;
    int samples = 0;
    int opengl = 0;
    if (!PyArg_ParseTuple(args, "s#O|ip", &json, &length, &packs, &samples, &opengl))
        return nullptr;
    srpss_core::ModeProgram program;
    if (!programArgument(json, length, packs, &program))
        return nullptr;
    QJsonObject out;
    for (const srpss_core::TargetDeclaration &decl : program.targets) {
        QColor colour;
        if (srpss_core::scenePassClearColour(decl, samples > 0 ? samples : decl.samples, !opengl, &colour))
            out.insert(QString::fromLatin1(decl.name),
                       QJsonArray { double(colour.redF()), double(colour.greenF()), double(colour.blueF()),
                                    double(colour.alphaF()) });
        else
            out.insert(QString::fromLatin1(decl.name), QJsonValue::Null);
    }
    return pyJson(out);
}

// GPU-free diagnostic preparation only. No QObject, render resource, global registry or Python reference is retained.
// A capsule owns its parsed schema and reflected program until the last Python reference goes away. Calls keep the
// GIL and read these values through const references; every changing input and output remains local to the call.
constexpr char kPreparedModeBlocksCapsule[] = "srpss.native.prepared_mode_blocks.v1";

struct PreparedModeBlocks
{
    PreparedModeBlocks(const QSharedPointer<const srpss_core::RuntimeSchema> &schemaIn,
                       const srpss_core::ModeProgram &programIn) : schema(schemaIn), program(programIn) {}

    const QSharedPointer<const srpss_core::RuntimeSchema> schema;
    const srpss_core::ModeProgram program;
};

void preparedModeBlocksDelete(PyObject *capsule)
{
    PyObject *type = nullptr, *value = nullptr, *traceback = nullptr;
    PyErr_Fetch(&type, &value, &traceback);
    delete static_cast<PreparedModeBlocks *>(PyCapsule_GetPointer(capsule, kPreparedModeBlocksCapsule));
    PyErr_Restore(type, value, traceback);
}

bool modeBlocksCorrection(PyObject *argument, float *correction)
{
    if (!argument || argument == Py_None)
        return true;
    // The limited API's function forms, as the other sequence arguments here.
    if (!PySequence_Check(argument) || PySequence_Size(argument) != 16) {
        PyErr_SetString(PyExc_ValueError, "a clip correction is 16 numbers (column-major)");
        return false;
    }
    for (Py_ssize_t k = 0; k < 16; ++k) {
        PyObject *item = PySequence_GetItem(argument, k); // a new reference
        if (!item)
            return false;
        const double number = PyFloat_AsDouble(item);
        Py_DECREF(item);
        if (PyErr_Occurred())
            return false;
        correction[k] = float(number);
    }
    return true;
}

// Both diagnostic entry points use the same admission, production packing and result conversion. Facts are optional:
// the prepared caller requests them on its first successful input, then reuses their invariant source attribution.
PyObject *modeBlocksResult(const srpss_core::RuntimeSchema &schema, const srpss_core::ModeProgram &program,
                           const char *settingsJson, Py_ssize_t settingsLength, const char *record,
                           Py_ssize_t recordLength, const char *cardJson, Py_ssize_t cardLength,
                           int targetWidth, int targetHeight, const float *correction, bool withFacts)
{
    QJsonObject settings;
    srpss_core::ModeCard card;
    if (!settingsArgument(settingsJson, settingsLength, &settings)
        || (cardJson && !cardArgument(cardJson, cardLength, &card)))
        return nullptr;
    QList<QByteArray> blocks;
    QJsonObject facts;
    QString reason;
    if (!srpss_core::modeBlocks(schema, program, settings, card, QSize(targetWidth, targetHeight),
                                QByteArray(record, qsizetype(recordLength)), &blocks, withFacts ? &facts : nullptr,
                                &reason, correction)) {
        PyErr_SetString(PyExc_ValueError, reason.toUtf8().constData());
        return nullptr;
    }
    PyObject *list = PyList_New(0);
    if (!list)
        return nullptr;
    for (const QByteArray &block : blocks) {
        PyObject *bytes = PyBytes_FromStringAndSize(block.constData(), Py_ssize_t(block.size()));
        if (!bytes || PyList_Append(list, bytes) < 0) {
            Py_XDECREF(bytes);
            Py_DECREF(list);
            return nullptr;
        }
        Py_DECREF(bytes);
    }
    PyObject *information = nullptr;
    if (withFacts) {
        facts.insert(QStringLiteral("program"), program.toJson());
        facts.insert(QStringLiteral("schema"), schema.toJson());
        information = pyJson(facts);
    } else {
        Py_INCREF(Py_None);
        information = Py_None;
    }
    if (!information) {
        Py_DECREF(list);
        return nullptr;
    }
    return Py_BuildValue("(NN)", list, information);
}

PyObject *mode_blocks_prepare(PyObject *, PyObject *args)
{
    const char *schemaJson = "", *json = "";
    Py_ssize_t schemaLength = 0, length = 0;
    PyObject *packs = nullptr;
    if (!PyArg_ParseTuple(args, "s#s#O", &schemaJson, &schemaLength, &json, &length, &packs))
        return nullptr;
    const QSharedPointer<const srpss_core::RuntimeSchema> schema = schemaArgument(schemaJson, schemaLength);
    srpss_core::ModeProgram program;
    if (!schema || !programArgument(json, length, packs, &program))
        return nullptr;
    std::unique_ptr<PreparedModeBlocks> prepared(new (std::nothrow) PreparedModeBlocks(schema, program));
    if (!prepared)
        return PyErr_NoMemory();
    PyObject *capsule = PyCapsule_New(prepared.get(), kPreparedModeBlocksCapsule, preparedModeBlocksDelete);
    if (capsule)
        prepared.release();
    return capsule;
}

PyObject *mode_blocks_prepared(PyObject *, PyObject *args)
{
    PyObject *capsule = nullptr, *correctionArgument = nullptr;
    const char *settingsJson = "", *record = nullptr, *cardJson = nullptr;
    Py_ssize_t settingsLength = 0, recordLength = 0, cardLength = 0;
    int targetWidth = 0, targetHeight = 0, withFacts = 0;
    if (!PyArg_ParseTuple(args, "Os#y#z#(ii)|Op", &capsule, &settingsJson, &settingsLength, &record, &recordLength,
                          &cardJson, &cardLength, &targetWidth, &targetHeight, &correctionArgument, &withFacts))
        return nullptr;
    const auto *prepared = static_cast<const PreparedModeBlocks *>(PyCapsule_GetPointer(capsule,
                                                                                       kPreparedModeBlocksCapsule));
    if (!prepared)
        return nullptr;
    float correction[16] = {};
    if (!modeBlocksCorrection(correctionArgument, correction))
        return nullptr;
    return modeBlocksResult(*prepared->schema, prepared->program, settingsJson, settingsLength, record, recordLength,
                            cardJson, cardLength, targetWidth, targetHeight,
                            correctionArgument && correctionArgument != Py_None ? correction : nullptr, withFacts != 0);
}

PyObject *mode_blocks(PyObject *, PyObject *args)
{
    const char *schemaJson = "";
    Py_ssize_t schemaLength = 0;
    const char *json = "";
    Py_ssize_t length = 0;
    PyObject *packs = nullptr;
    const char *settingsJson = "";
    Py_ssize_t settingsLength = 0;
    const char *record = nullptr;
    Py_ssize_t recordLength = 0;
    const char *cardJson = nullptr;
    Py_ssize_t cardLength = 0;
    int targetWidth = 0;
    int targetHeight = 0;
    PyObject *correctionArgument = nullptr;   // N3.2: an optional clip correction (16 floats, column-major)
    if (!PyArg_ParseTuple(args, "s#s#Os#y#z#(ii)|O", &schemaJson, &schemaLength, &json, &length, &packs, &settingsJson,
                          &settingsLength, &record, &recordLength, &cardJson, &cardLength, &targetWidth, &targetHeight,
                          &correctionArgument))
        return nullptr;
    float correction[16] = {};
    const bool corrected = correctionArgument && correctionArgument != Py_None;
    if (!modeBlocksCorrection(correctionArgument, correction))
        return nullptr;
    const QSharedPointer<const srpss_core::RuntimeSchema> schema = schemaArgument(schemaJson, schemaLength);
    srpss_core::ModeProgram program;
    if (!schema || !programArgument(json, length, packs, &program))
        return nullptr;
    return modeBlocksResult(*schema, program, settingsJson, settingsLength, record, recordLength, cardJson, cardLength,
                            targetWidth, targetHeight, corrected ? correction : nullptr, true);
}

PyObject *mode_program_layout(PyObject *, PyObject *args)
{
    const char *json = "";
    Py_ssize_t length = 0;
    PyObject *packs = nullptr;
    if (!PyArg_ParseTuple(args, "s#O", &json, &length, &packs))
        return nullptr;
    srpss_core::ModeProgram program;
    if (!programArgument(json, length, packs, &program))
        return nullptr;
    return pyJson(program.toJson());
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

// 19 Dec: programs parsed in turn with one item's unpacked shaders (GPU-free): after each, the shaders it holds and
// the packs it has decompressed in all.
PyObject *mode_program_unpacked_counts(PyObject *, PyObject *args)
{
    PyObject *programs = nullptr;
    if (!PyArg_ParseTuple(args, "O", &programs))
        return nullptr;
    const Py_ssize_t count = PySequence_Size(programs);
    if (count < 0)
        return nullptr;
    srpss_core::UnpackedShaders unpacked;
    PyObject *out = PyList_New(count);
    for (Py_ssize_t i = 0; out && i < count; ++i) {
        PyObject *entry = PySequence_GetItem(programs, i); // a new reference
        const char *json = "";
        Py_ssize_t length = 0;
        PyObject *packs = nullptr;
        srpss_core::ModeProgram program;
        const bool parsed = entry && PyArg_ParseTuple(entry, "s#O", &json, &length, &packs)
            && programArgument(json, length, packs, &program, &unpacked);
        Py_XDECREF(entry);
        PyObject *pair = parsed ? Py_BuildValue("(nK)", Py_ssize_t(unpacked.size()),
                                                static_cast<unsigned long long>(unpacked.unpacked()))
                                : nullptr;
        if (!pair || PyList_SetItem(out, i, pair) < 0)     // PyList_SetItem steals the pair
            Py_CLEAR(out);
    }
    return out;
}

// Audit 14 Nov, L2: one block of a pack packed from name -> numbers, as the core packs it (GPU-free).
PyObject *program_block_pack(PyObject *, PyObject *args)
{
    PyObject *pack = nullptr;
    const char *blockName = nullptr;
    const char *json = "";
    Py_ssize_t length = 0;
    if (!PyArg_ParseTuple(args, "Oss#", &pack, &blockName, &json, &length))
        return nullptr;
    QByteArray qsb;
    QJsonObject values;
    if (!packArgument(pack, &qsb) || !settingsArgument(json, length, &values))
        return nullptr;
    if (qsb.isEmpty()) {
        PyErr_SetString(PyExc_ValueError, "a pack is the bytes of a .qsb");
        return nullptr;
    }
    const srpss_core::BlockLayout layout = srpss_core::BlockLayout::reflect(QShader::fromSerialized(qsb),
                                                                            QByteArray(blockName));
    if (!layout.valid()) {
        PyErr_Format(PyExc_ValueError, "the pack holds no block named %s", blockName);
        return nullptr;
    }
    srpss_core::BlockValues block(layout);
    QString error;
    if (!block.setJson(values, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    QJsonObject facts;
    facts.insert(QStringLiteral("layout"), layout.toJson());
    facts.insert(QStringLiteral("unfilled"), QJsonArray::fromStringList(block.unfilled()));
    return Py_BuildValue("(y#N)", block.bytes().constData(), Py_ssize_t(block.bytes().size()), pyJson(facts));
}

// ---------------------------------------------------------------- the packet reader (N2.3: D1, D2, the transport rule)

// A reader behind a handle is owned by its references: the handle's own and one per read in progress (a read with the
// pause_in_copy hook runs with the GIL released, so another Python thread may close the handle meanwhile). A close only
// retires the reader and drops the handle's reference; whoever drops the last one (the reading thread, when a read was
// in progress) releases and deletes it there, so a close never unmaps a view a read is copying (audit, 14 Nov:
// fix-soon 3; the render-thread retire job is the bound stream's form of the same rule, spectrum.h).
struct ReaderEntry
{
    srpss_core::PacketReader *reader = nullptr;
    qint64 handle = 0;
    QAtomicInt refs { 1 };
};

struct Readers
{
    qint64 next = 1;
    QHash<qint64, ReaderEntry *> live;     // the handles Python holds (the GIL guards them)
    QMutex closingMutex;                   // guards `closing` (the last reference may drop without the GIL)
    QHash<qint64, ReaderEntry *> closing;  // closed while a read held them: reachable only for the hook's resume
};

Readers &readers()
{
    static Readers &r = *new Readers;
    return r;
}

ReaderEntry *entryOf(long long handle)
{
    ReaderEntry *entry = readers().live.value(handle, nullptr);
    if (!entry)
        PyErr_Format(PyExc_KeyError, "no packet reader %lld (closed, or never created)", handle);
    return entry;
}

srpss_core::PacketReader *readerOf(long long handle)
{
    ReaderEntry *entry = entryOf(handle);
    return entry ? entry->reader : nullptr;
}

// Drops one reference; the last one releases the reader on this thread (its consumer's) and deletes it.
void dropReference(ReaderEntry *entry)
{
    if (entry->refs.deref())
        return;
    {
        QMutexLocker lock(&readers().closingMutex);
        readers().closing.remove(entry->handle);
    }
    entry->reader->retire();
    entry->reader->release();
    delete entry->reader;
    delete entry;
}

PyObject *pyU32(quint32 value)
{
    return PyLong_FromUnsignedLong(static_cast<unsigned long>(value));
}

PyObject *pyU64(quint64 value)
{
    return PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(value));
}

PyObject *slotHeadDict(const srpss_core::SlotHead &head)
{
    PyObject *d = PyDict_New();
    if (!d)
        return nullptr;
    put(d, "sequence", pyU64(head.sequence));
    put(d, "payload_bytes", pyU32(head.payloadBytes));
    put(d, "payload_schema", pyU32(head.payloadSchema));
    put(d, "logical_timestamp", PyFloat_FromDouble(head.logicalTimestamp));
    if (std::isnan(head.sourceTimestamp)) {
        Py_INCREF(Py_None);
        put(d, "source_timestamp", Py_None);
    } else {
        put(d, "source_timestamp", PyFloat_FromDouble(head.sourceTimestamp));
    }
    put(d, "flags", pyU32(head.flags));
    put(d, "protected_edge_mask", pyU32(head.protectedEdgeMask));
    put(d, "runtime_generation", pyU32(head.runtimeGeneration));
    put(d, "engine_generation", pyU32(head.engineGeneration));
    put(d, "activation_id", pyU32(head.activationId));
    put(d, "mode_code", pyU32(head.modeCode));
    put(d, "publish_ns", pyU64(head.publishNs));
    return d;
}

double recordF64(const char *data, quint32 offset)
{
    double value;
    std::memcpy(&value, data + offset, sizeof value);
    return value;
}

quint32 recordU32(const char *data, quint32 offset)
{
    quint32 value;
    std::memcpy(&value, data + offset, sizeof value);
    return value;
}

// One element of a field (a u32, an f64, or an f64x4 as a 4-tuple), as the reference decoder's struct.unpack gives it.
PyObject *recordElement(const char *data, srpss_core::frame_abi::FieldKind kind, quint32 offset)
{
    using srpss_core::frame_abi::FieldKind;
    switch (kind) {
    case FieldKind::U32:
        return pyU32(recordU32(data, offset));
    case FieldKind::F64:
        return PyFloat_FromDouble(recordF64(data, offset));
    case FieldKind::F64x4: {
        PyObject *tuple = PyTuple_New(4);
        if (!tuple)
            return nullptr;
        for (Py_ssize_t i = 0; i < 4; ++i)
            PyTuple_SetItem(tuple, i, PyFloat_FromDouble(recordF64(data, offset + quint32(i) * 8))); // steals
        return tuple;
    }
    case FieldKind::F32: { // D15 choice B: one float of a stream's bytes
        float value = 0.0f;
        std::memcpy(&value, data + offset, sizeof(value));
        return PyFloat_FromDouble(static_cast<double>(value));
    }
    }
    Py_RETURN_NONE;
}

quint32 elementBytes(srpss_core::frame_abi::FieldKind kind)
{
    using srpss_core::frame_abi::FieldKind;
    return kind == FieldKind::U32 || kind == FieldKind::F32 ? 4u : kind == FieldKind::F64 ? 8u : 32u;
}

// The record's fields by name in the reference decoder's order (header words excluded): the C++ decode the parity
// harness compares bit for bit with spectrum_native_schema.decode.
PyObject *recordFields(const srpss_core::frame_abi::Schema &schema, const QByteArray &record)
{
    PyObject *d = PyDict_New();
    if (!d)
        return nullptr;
    const char *data = record.constData();
    for (quint32 i = 0; i < schema.fieldCount; ++i) {
        const srpss_core::frame_abi::Field &field = schema.fields[i];
        PyObject *value = nullptr;
        if (field.count == 1) {
            value = recordElement(data, field.kind, field.offset);
        } else {
            value = PyTuple_New(Py_ssize_t(field.count));
            for (quint32 j = 0; value && j < field.count; ++j)
                PyTuple_SetItem(value, Py_ssize_t(j),
                                recordElement(data, field.kind, field.offset + j * elementBytes(field.kind)));
        }
        if (!value) {
            Py_DECREF(d);
            return nullptr;
        }
        put(d, field.name, value);
    }
    return d;
}

PyObject *packet_reader_open(PyObject *, PyObject *args)
{
    const char *name = nullptr;
    const char *config = "";
    Py_ssize_t length = 0;
    const char *schemaJson = "";
    Py_ssize_t schemaLength = 0;
    if (!PyArg_ParseTuple(args, "s|s#s#", &name, &config, &length, &schemaJson, &schemaLength))
        return nullptr;
    srpss_core::PacketReaderConfig parsed;
    QString error;
    if (length && !srpss_core::PacketReaderConfig::fromJson(QByteArray(config, qsizetype(length)), &parsed, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    if (schemaLength) { // N2.9: a generic mode's schema, admitted beside the compiled table
        parsed.runtimeSchema = srpss_core::RuntimeSchema::fromJson(QByteArray(schemaJson, qsizetype(schemaLength)),
                                                                   &error);
        if (!parsed.runtimeSchema) {
            PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
            return nullptr;
        }
    }
    srpss_core::PacketReader *reader = srpss_core::PacketReader::open(QString::fromUtf8(name), parsed, &error);
    if (!reader) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    const qint64 handle = readers().next++;
    auto *entry = new ReaderEntry;
    entry->reader = reader;
    entry->handle = handle;
    readers().live.insert(handle, entry);
    return PyLong_FromLongLong(handle);
}

PyObject *packet_reader_read(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    ReaderEntry *entry = entryOf(handle);
    if (!entry)
        return nullptr;
    entry->refs.ref(); // the read's own reference: a close meanwhile leaves the release to this thread
    srpss_core::PacketReader *reader = entry->reader;
    srpss_core::ReadResult result = srpss_core::ReadResult::Nothing;
    if (reader->pausesInCopy()) {
        // The D1 hook holds the read until another Python thread resumes it (that thread never closes this handle).
        Py_BEGIN_ALLOW_THREADS
        result = reader->read();
        Py_END_ALLOW_THREADS
    } else {
        result = reader->read();
    }
    dropReference(entry);
    const char *name = srpss_core::readResultName(result);
    return PyUnicode_FromString(name);
}

PyObject *packet_reader_wait_paused(PyObject *, PyObject *args)
{
    long long handle = 0;
    int timeoutMs = 0;
    if (!PyArg_ParseTuple(args, "Li", &handle, &timeoutMs))
        return nullptr;
    srpss_core::PacketReader *reader = readerOf(handle);
    if (!reader)
        return nullptr;
    bool paused = false;
    Py_BEGIN_ALLOW_THREADS
    paused = reader->waitPaused(timeoutMs);
    Py_END_ALLOW_THREADS
    return PyBool_FromLong(paused ? 1 : 0);
}

PyObject *packet_reader_resume(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    if (ReaderEntry *entry = readers().live.value(handle, nullptr)) {
        entry->reader->resume();
        Py_RETURN_NONE;
    }
    {
        // A handle closed while its read was paused: still resumable until that read lets go of it.
        QMutexLocker lock(&readers().closingMutex);
        if (ReaderEntry *entry = readers().closing.value(handle, nullptr)) {
            entry->reader->resume();
            Py_RETURN_NONE;
        }
    }
    PyErr_Format(PyExc_KeyError, "no packet reader %lld (closed, or never created)", handle);
    return nullptr;
}

PyObject *packet_reader_head(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::PacketReader *reader = readerOf(handle);
    if (!reader)
        return nullptr;
    srpss_core::SlotHead head;
    if (!reader->readHead(&head))
        Py_RETURN_NONE;
    return slotHeadDict(head);
}

PyObject *packet_reader_frame(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::PacketReader *reader = readerOf(handle);
    if (!reader)
        return nullptr;
    srpss_core::SlotHead head;
    const QByteArray *record = nullptr;
    if (!reader->retained(&head, &record))
        Py_RETURN_NONE;
    PyObject *d = slotHeadDict(head);
    if (!d)
        return nullptr;
    put(d, "payload", PyBytes_FromStringAndSize(record->constData(), Py_ssize_t(record->size())));
    const srpss_core::frame_abi::Schema *schema = reader->retainedSchema();
    if (schema) {
        PyObject *fields = recordFields(*schema, *record);
        if (!fields) {
            Py_DECREF(d);
            return nullptr;
        }
        put(d, "fields", fields);
    } else {
        Py_INCREF(Py_None);
        put(d, "fields", Py_None);
    }
    return d;
}

PyObject *packet_reader_drop(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::PacketReader *reader = readerOf(handle);
    if (!reader)
        return nullptr;
    reader->dropRetainedFrame();
    Py_RETURN_NONE;
}

PyObject *packet_reader_retire(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::PacketReader *reader = readerOf(handle);
    if (!reader)
        return nullptr;
    reader->retire();
    Py_RETURN_NONE;
}

PyObject *packet_reader_release(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::PacketReader *reader = readerOf(handle);
    if (!reader)
        return nullptr;
    reader->release();
    Py_RETURN_NONE;
}

PyObject *packet_reader_state(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::PacketReader *reader = readerOf(handle);
    if (!reader)
        return nullptr;
    return pyJson(reader->stateJson());
}

PyObject *packet_reader_close(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    ReaderEntry *entry = readers().live.take(handle);
    if (!entry) {
        PyErr_Format(PyExc_KeyError, "no packet reader %lld (closed, or never created)", handle);
        return nullptr;
    }
    // Retiring at once (no copy starts after it); the release is the last reference's (a read in progress keeps it).
    entry->reader->retire();
    QJsonObject state = entry->reader->stateJson();
    bool readInProgress = false;
    {
        QMutexLocker lock(&readers().closingMutex);
        readInProgress = entry->refs.loadAcquire() > 1;
        if (readInProgress)
            readers().closing.insert(entry->handle, entry);
    }
    state.insert(QStringLiteral("released_by"), readInProgress ? QStringLiteral("the reading thread")
                                                               : QStringLiteral("the closing thread"));
    dropReference(entry);
    return pyJson(state);
}

PyObject *packet_reader_live(PyObject *, PyObject *)
{
    QJsonObject o = srpss_core::PacketReader::liveJson();
    o.insert(QStringLiteral("handles"), int(readers().live.size()));
    QMutexLocker lock(&readers().closingMutex);
    o.insert(QStringLiteral("closing"), int(readers().closing.size()));
    return pyJson(o);
}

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

// The live backdrop items by handle, kept as the composites' table is: an item leaves it when it is destroyed, by
// backdrop_destroy or with its parent item (its QObject::destroyed). Before, an item deleted with its parent (a card or
// scene root retired without the owner's destroy) left a null entry for the rest of the process. Handles are never
// reused, so a handle below ``next`` and not in the table is a gone item. The table is never destroyed: a destroyed
// signal may come during the process's exit, after the statics.
struct Backdrops
{
    qint64 next = 1;
    QHash<qint64, QPointer<srpss_core::BackdropItem>> live;
};

Backdrops &backdrops()
{
    static Backdrops *b = new Backdrops;
    return *b;
}

int backdropHandleCount()
{
    return int(backdrops().live.size());
}

bool backdropWasIssued(long long handle)
{
    return handle > 0 && handle < backdrops().next;
}

srpss_core::BackdropItem *backdropOf(long long handle)
{
    srpss_core::BackdropItem *item = backdrops().live.value(handle).data();
    if (item)
        return item;
    if (backdropWasIssued(handle))
        PyErr_Format(PyExc_RuntimeError, "backdrop %lld was destroyed, or deleted with its parent item", handle);
    else
        PyErr_Format(PyExc_KeyError, "no backdrop %lld (never created)", handle);
    return nullptr;
}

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

PyObject *backdrop_levels(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::BackdropItem *item = backdropOf(handle);
    if (!item)
        return nullptr;
    QList<srpss_core::BackdropLevelPixels> levels;
    if (!item->takeLevels(&levels))
        Py_RETURN_NONE;
    PyObject *list = PyList_New(0);
    for (const srpss_core::BackdropLevelPixels &level : levels) {
        const QByteArray name = level.name.toUtf8();
        PyObject *entry = Py_BuildValue("(s#iiy#)", name.constData(), Py_ssize_t(name.size()), level.size.width(),
                                        level.size.height(), level.rgba.constData(), Py_ssize_t(level.rgba.size()));
        if (!entry) {
            Py_DECREF(list);
            return nullptr;
        }
        PyList_Append(list, entry);
        Py_DECREF(entry);
    }
    return list;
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

PyObject *backdrop_pyramid_sizes(PyObject *, PyObject *args)
{
    int width = 0;
    int height = 0;
    if (!PyArg_ParseTuple(args, "ii", &width, &height))
        return nullptr;
    QJsonArray sizes;
    for (const QSize &s : srpss_core::backdropPyramidSizes(QSize(width, height)))
        sizes.append(QJsonArray { s.width(), s.height() });
    QJsonArray names;
    for (int i = 0; i < int(srpss_core::BackdropLevel::Count); ++i)
        names.append(srpss_core::backdropLevelName(srpss_core::BackdropLevel(i)));
    QJsonObject o;
    o.insert(QStringLiteral("sizes"), sizes);
    o.insert(QStringLiteral("levels"), names);
    return pyJson(o);
}

PyMethodDef methods[] = {
    { "runtime_info", runtime_info, METH_NOARGS,
      "() -> dict: version, ABI, the compiled and running Qt, the compiler, the loaded Qt and MSVC runtime DLLs." },
    { "process_counters", process_counters, METH_NOARGS,
      "() -> JSON str: handles, GDI and USER objects, threads, private bytes, working set (lifecycle proofs)." },
    { "vulkan_instance_create", vulkan_instance_create, METH_VARARGS,
      "(validation=False) -> JSON str: the process's Vulkan instance (D6); validation only in a harness." },
    { "vulkan_instance_destroy", vulkan_instance_destroy, METH_NOARGS,
      "() -> JSON str: destroys it after every device; the steps and the validation messages per phase." },
    { "vulkan_keep_window_devices", vulkan_keep_window_devices, METH_VARARGS,
      "(most) -> JSON str: up to `most` devices of closed windows rest for the next windows instead of being destroyed "
      "(0, the default: none, those resting destroyed); most, resting, kept_total, taken_total. GUI thread." },
    { "vulkan_set_phase", vulkan_set_phase, METH_VARARGS,
      "(phase) -> None: the phase the validation messages that follow are counted under." },
    { "host_attach", host_attach, METH_VARARGS,
      "(kind 'window', quick_window_address) | ('hidden', 0, width, height, threaded=True, dpr=1.0, timestamps=False) "
      "-> int handle: a host with its frame driver attached (D5.1, D5.2); a hidden host's size is device pixels; "
      "timestamps: its QRhi times whole frames (EnableTimestamps)." },
    { "host_set_dpr", host_set_dpr, METH_VARARGS,
      "(handle, dpr) -> None: the hidden host renders its device pixels at this device pixel ratio." },
    { "host_read", host_read, METH_VARARGS,
      "(handle, deadline_s=60) -> dict: the hidden host renders one frame and reads Qt Quick's target back (raw rows, "
      "size, y_up_in_framebuffer, frame); a frame past its deadline wedges the host (RuntimeError naming its step)." },
    { "host_reattach", host_reattach, METH_VARARGS, "(handle) -> None: a new frame driver on the host's window." },
    { "host_detach", host_detach, METH_VARARGS,
      "(handle, at_frame_edge=False) -> None: the frame driver stops and releases on the render thread; at_frame_edge "
      "(N3.6, harness, a hidden host) releases inside its next frame as a window host does." },
    { "raw_vulkan_counts", raw_vulkan_counts, METH_NOARGS,
      "() -> JSON str: N3.6's deferred raw Vulkan objects: deferred, released at frame edges, released at idle, "
      "pending." },
    { "mesh_shader_counts", mesh_shader_counts, METH_NOARGS,
      "() -> JSON str: ABI 86's mesh forms: draws, workgroups, pipelines, vertex_forms (passes built without theirs)." },
    { "host_state", host_state, METH_VARARGS, "(handle) -> JSON str: the host and its frame drivers." },
    { "host_set_content", host_set_content, METH_VARARGS,
      "(handle, quick_item_address) -> None: the hidden host renders this item (0: none)." },
    { "host_frames", host_frames, METH_VARARGS,
      "(handle, count=1, deadline_s=60) -> None: the hidden host renders frames, each within its deadline: one past it "
      "wedges the host (RuntimeError naming the frame's step; every later call but close and state refuses; close "
      "leaks the render thread, window, render control and device that frame holds)." },
    { "host_invalidate_scene_graph", host_invalidate_scene_graph, METH_VARARGS,
      "(handle) -> None: harness; invalidate the hidden host's actual scene graph on its render thread; close next." },
    { "host_force_device_lost", host_force_device_lost, METH_VARARGS,
      "(handle, swap_device=True) -> None: harness (N3.6); the hidden host's next frame takes the lost path (a new "
      "device, Qt's QRhi and every core object made again); swap_device False keeps the device (the control)." },
    { "host_inject_device_lost", host_inject_device_lost, METH_VARARGS,
      "(handle, sticky=False) -> None: harness (N3.6 audit 11 M1, Vulkan); Qt's queue answers its next vkQueueSubmit "
      "(sticky: every one until the device goes) with VK_ERROR_DEVICE_LOST, so Qt's QRhi reports the loss itself. A "
      "hidden or (ABI 50) a window host: a window's loss is met by Qt's own render loop." },
    { "vulkan_device_create_failures", vulkan_device_create_failures, METH_VARARGS,
      "(count=-1) -> JSON str: harness (N3.6 audit 11 M2); the next count device creations fail as vkCreateDevice "
      "failing (count < 0 only reads): remaining, forced, and the submit loss injection's counts." },
    { "vulkan_extension_list_failures", vulkan_extension_list_failures, METH_VARARGS,
      "(failures=-1, incomplete=-1) -> JSON str: harness (ABI 90); the next lists of extensions (the instance's, a "
      "layer's, a device's) fail, and the next answers of one say it grew between its two calls (below 0 only reads): "
      "failures and incomplete, each with remaining and forced." },
    { "rhi_owned_counts", rhi_owned_counts, METH_NOARGS,
      "() -> JSON str: N3.6 audit 11 L1; the core's QRhi resource wrappers live (live_total)." },
    { "host_close", host_close, METH_VARARGS,
      "(handle) -> JSON str: detaches; a hidden host also tears down its window and device." },
    { "host_probe", host_probe, METH_VARARGS,
      "(handle, config_json='') -> None: the probe pass from the next frame; empty removes it." },
    { "host_probe_readback", host_probe_readback, METH_VARARGS,
      "(handle) -> None: the next recorded probe pass reads its target back." },
    { "host_probe_result", host_probe_result, METH_VARARGS,
      "(handle) -> dict | None: the last completed probe readback (facts JSON, raw RGBA rows, size, frame)." },
    { "host_load", host_load, METH_VARARGS,
      "(handle, config_json='') -> None: the known-cost pass (width, height, draws, iterations, timing 'pass' or "
      "'before') from the next frame; empty removes it." },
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
    { "gpu_timer_live", gpu_timer_live, METH_NOARGS,
      "() -> JSON str: GPU timers alive in the process and their query objects (pools, queries)." },
    { "live_hosts", live_hosts, METH_NOARGS, "() -> int: hosts not closed." },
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
    { "composite_live", composite_live, METH_NOARGS,
      "() -> JSON str: composite items, surfaces and their QRhi objects alive in the process, Spectrum sources and "
      "their QRhi objects." },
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
    { "composite_spectrum_head", composite_spectrum_head, METH_VARARGS,
      "(handle) -> dict | None: the bound stream's newest whole slot head; consumes nothing (D2's head read)." },
    { "composite_spectrum_state", composite_spectrum_state, METH_VARARGS,
      "(handle) -> JSON str: the stream, its reader, the card, syncs, accepted frames, records and draws." },
    { "composite_spectrum_wait_paused", composite_spectrum_wait_paused, METH_VARARGS,
      "(handle, timeout_ms) -> bool: the pause_in_copy hook: the bound reader is paused inside a copy." },
    { "composite_spectrum_retire", composite_spectrum_retire, METH_VARARGS,
      "(handle) -> None: the bound stream stores Retiring at once (any thread; D1); unbind releases it." },
    { "composite_spectrum_resume", composite_spectrum_resume, METH_VARARGS,
      "(handle) -> None: the pause_in_copy hook: the paused read goes on." },
    { "spectrum_block", spectrum_block, METH_VARARGS,
      "(record_bytes, presentation_json, qsb_bytes | None, settings_json) -> (bytes | None, facts JSON str): the "
      "SpectrumDraw block the native Spectrum uploads for this record, card and program (GPU-free; None when nothing "
      "is drawn, with the reason; facts' 'unfilled' names members no side filled)." },
    { "spectrum_block_layout", spectrum_block_layout, METH_VARARGS,
      "(qsb_bytes | None = None) -> JSON str: SpectrumDraw as the pack reflects it (size, binding, members) and the "
      "members the core fills per frame ('frame_members')." },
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
    { "field_recipe_check", field_recipe_check, METH_VARARGS,
      "(recipe_json, packs, blocks) -> JSON str: ABI 43, GPU-free: the recipe's admission against its packs' "
      "reflection ({ok, error?, recipe?: the reflected bindings per dispatch})." },
    { "field_counts", field_counts, METH_NOARGS,
      "() -> JSON str: ABI 43, the field recorders' counts (recipes recorded, dispatches, pipelines made, recorders)." },
    { "window_edges_self_test", window_edges_self_test, METH_NOARGS,
      "() -> JSON str: audit N38 M1, GPU-free: a window's frame count with two drivers' edges in each of two frames "
      "(edges seen, total): one per frame." },
    { "gpu_timer_ring_simulation", gpu_timer_ring_simulation, METH_VARARGS,
      "(ring, frames, lag, abandon, frames_in_flight=0, read_edges=0) -> JSON str: R-223, GPU-free: the GPU timer's "
      "ring over frames whose results arrive lag edges late (< 0: never), with or without abandoning a slot unread "
      "longer than the ring; ABI 91: frames_in_flight > 0 with Vulkan's fence, read_edges > 0 in place of the timer's "
      "own rule ({timed, results, stale, busy, abandoned, ring_frames})." },
    { "content_latch_simulation", content_latch_simulation, METH_VARARGS,
      "(records_per_second, seconds, fails_for_seconds) -> JSON str: ABI 91, GPU-free: when a content whose every build "
      "fails for that long (< 0: for good) is tried again with the same inputs, and when it stands ({tries, stands_at, "
      "retry_every, retries, slow_retry_s})." },
    { "job_counts", job_counts, METH_NOARGS,
      "() -> JSON str: N3.8, the job services' process-wide counts (services, threads, jobs queued and running, images "
      "held and their bytes, releases pending, wake-ups) and the windows' retiring images." },
    { "job_services_state", job_services_state, METH_VARARGS,
      "(with_log=False) -> JSON str: every device's job service (its QRhi's facts, counts, and the last jobs' times)." },
    { "job_services_wait_idle", job_services_wait_idle, METH_VARARGS,
      "(timeout_ms=5000) -> bool: a harness's wait (GIL released) until every job service has nothing queued, running "
      "or waiting for release." },
    { "job_service_self_test", job_service_self_test, METH_VARARGS,
      "(script_json) -> JSON str: N3.8's GPU-free test of the job service's thread, latch, cancellation and teardown "
      "under a scripted backend (tests/test_native_core_jobs.py)." },
    { "pipeline_cache_self_test", pipeline_cache_self_test, METH_VARARGS,
      "(directory) -> JSON str: N3.6's GPU-free test of the core's pipeline cache file (the format's accept and every "
      "refusal, the round trip, two writers replacing it while it is read) in directory "
      "(tests/test_native_core_pipeline_cache.py)." },
    { "take_pipeline_notes", take_pipeline_notes, METH_NOARGS,
      "() -> ([(key, recipe, asker, ms)], [(label, key)]): ABI 92, what came since the last call (pipeline_door.h): the "
      "first pipeline of each key each asker made ('window': a frame waited for it, 'job', 'twin', 'list'), its recipe "
      "as bytes and what it took; and which labels draw with which keys, made for them or not. Each told once." },
    { "pipelines_in_flight", pipelines_in_flight, METH_NOARGS,
      "() -> int: ABI 92, how many pipelines the process makes now, on any thread, the drawing one's among them." },
    { "pipelines_state", pipelines_state, METH_NOARGS,
      "() -> JSON str: ABI 92, the door's counts by asker (made, failed, long, ms, longest_ms, keys), the pipelines "
      "held, the ones no recipe holds with the reason, in_flight, the salt." },
    { "pipeline_salt", pipeline_salt, METH_VARARGS,
      "(number) -> None: ABI 92, harness: every shader module goes to the driver with this number in it (0: as it is), "
      "so no driver has seen it; recipes, keys and pictures stay." },
    { "pipeline_door_self_test", pipeline_door_self_test, METH_VARARGS,
      "(salt) -> JSON str: ABI 92, GPU-free (tests/test_native_core_pipelines.py)." },
    { "pipeline_recipe_facts", pipeline_recipe_facts, METH_VARARGS,
      "(recipe) -> JSON str: ABI 92, what a recipe's owner needs of its bytes: key, form, kind, backend, shaders "
      "[{stage, code}] by their names (shader_code_name), capabilities, samples, shading_rate, mesh and task limits; "
      "ValueError with the reason for bytes this core does not read." },
    { "shader_code_name", shader_code_name, METH_VARARGS,
      "(pack) -> str: ABI 92, the name recipes give this pack's code: BLAKE2b-256 of its SPIR-V, hex ('': it holds "
      "none)." },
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
    { "gl_shader_warm_state", gl_shader_warm_state, METH_VARARGS,
      "(with_log=False) -> JSON str: the OpenGL warmer's facts (started, setup_error, queued, pending, linked, failed, "
      "skipped, total_ms, max_ms, log)." },
    { "gl_shader_warm_stop", gl_shader_warm_stop, METH_NOARGS,
      "() -> None: GUI thread: the OpenGL warmer's thread stopped and joined, bounded (also at aboutToQuit, the "
      "application's destructor and the module's free); RuntimeError off the GUI thread." },
    { "mode_core_members", mode_core_members, METH_NOARGS,
      "() -> JSON str: the core's conventions, the members it fills for every mode ([name, components, from_card])." },
    { "mode_core_values", mode_core_values, METH_VARARGS,
      "(name, card_json, (target_w, target_h)) -> list of float: the core member's numbers for this card and target "
      "(its own row's values); KeyError for a name the core does not fill." },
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
    { "composite_mode_head", composite_mode_head, METH_VARARGS,
      "(handle) -> dict | None: the mode stream's newest whole slot head; consumes nothing." },
    { "composite_mode_state", composite_mode_state, METH_VARARGS,
      "(handle) -> JSON str: the stream, its schema and reader, the program, the settings, syncs, records and draws." },
    { "composite_mode_diagnostic_warm_all", composite_mode_diagnostic_warm_all, METH_VARARGS,
      "(handle, enabled) -> None: per-source diagnostic policy (default off). An existing record completes queued "
      "pipelines and prepares new texture/field generations through their canonical in-frame paths, then may draw "
      "immediately; requests no extra frame or target-texture readback. Reported as "
      "diagnostic_warm_all in mode state; ends with the source or an explicit disable." },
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
    { "composite_mode_target_read", composite_mode_target_read, METH_VARARGS,
      "(handle) -> None: N3.1, harness: a readback of every scene target's readable texture at the next record." },
    { "composite_mode_target_pixels", composite_mode_target_pixels, METH_VARARGS,
      "(handle) -> list | None: N3.1, harness: the readback once complete, each {name, level, size, content, format, samples, "
      "data} (rows top first on every backend)." },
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
    { "composite_mode_storage_read", composite_mode_storage_read, METH_VARARGS,
      "composite_mode_storage_read(handle): N3.3 harness, read every storage buffer and image back at the next record" },
    { "composite_mode_storage_data", composite_mode_storage_data, METH_VARARGS,
      "composite_mode_storage_data(handle) -> list | None: N3.3 harness, the storage readback once completed" },
    { "composite_mode_storage_capture", composite_mode_storage_capture, METH_VARARGS,
      "composite_mode_storage_capture(handle): N3.9, a display move's capture of every storage buffer at the next "
      "record" },
    { "composite_mode_storage_capture_state", composite_mode_storage_capture_state, METH_VARARGS,
      "composite_mode_storage_capture_state(handle) -> str: N3.9, the capture's state (none, pending, landed)" },
    { "composite_mode_storage_carry", composite_mode_storage_carry, METH_VARARGS,
      "composite_mode_storage_carry(source | None, target) -> int: N3.9, the source's landed capture as the target's "
      "seed (None withdraws it)" },
    { "compute_control", compute_control, METH_VARARGS,
      "compute_control(json): N3.3 harness, the compute proofs' negative controls (write_as_read, single_pass, "
      "trigger_every_record, skip_storage_release; ABI 33: no_float32_linear, a device without linear filtering of "
      "32-bit float formats)" },
    { "mesh_buffer_control", mesh_buffer_control, METH_VARARGS,
      "(controls_json) -> None: N3.2, harness: the proofs' negative controls (hide_draw_parameters, "
      "direct_first_instance, recreate_streams, skip_mesh_release, instances_past_used; ABI 41: hide_draw_indirect), "
      "process-wide." },
    { "mesh_buffer_arena_layout", mesh_buffer_arena_layout, METH_VARARGS,
      "([block sizes], alignment) -> ([offsets], size): D15 point 3's block arena layout (GPU-free)." },
    { "upscaler_benchmark", upscaler_benchmark, METH_VARARGS,
      "(vk_device_handle, width=3840, height=2160, frames=96, model='') -> dict: each upscaler's GPU time (19 Dec), "
      "DLSS's with the model of that letter (ABI 97)." },
    { "upscale_prepare", upscale_prepare, METH_VARARGS,
      "(method='dlss') -> None: the method ('dlss' or 'fsr') initialising on every core device, now and as each is made "
      "(ABI 75, 79; a mode drawing with it)." },
    { "upscale_state", upscale_state, METH_NOARGS,
      "() -> dict: each device's NGX hold and the upscale steps' lifted and evaluated frames (ABI 74); the features made "
      "and the last refused ones, each with its method, sizes and reason (ABI 89)." },
    { "upscale_availability", upscale_availability, METH_VARARGS,
      "(physical_device) -> JSON str: ABI 91; DLSS and FSR on a graphics card the core made a device on (a host's "
      "device names it, physical_device), each {available, why} and pending until the core's probe has answered." },
    { "upscale_steps", upscale_steps, METH_VARARGS,
      "(records_json) -> str: ABI 89, harness: what an upscaled card shows over a list of records, by the core's rule "
      "alone (scene_upscale.h upscaleSteps)." },
    { "upscaler_facts", upscaler_facts, METH_VARARGS,
      "(vk_device_handle, module_dir) -> dict: DLSS and FSR built in and available on a core device (19 Dec)." },
    { "vulkan_device_facts", vulkan_device_facts, METH_VARARGS,
      "(vk_device_handle) -> dict: N3.2, the limits and draw features of a device the core created ({} otherwise)." },
    { "scene_target_control", scene_target_control, METH_VARARGS,
      "(name, value) -> None: harness content_at_top, one_pixel_bucket, oversize_viewport, skip_scissor (0/1), "
      "allocation_steps (0..32; 0: all)." },
    { "scene_sample_counts_control", scene_sample_counts_control, METH_VARARGS,
      "([counts]) -> None: N3.1, harness: sample counts taken out of every device's supported set (the clamp's "
      "negative control); [] restores them." },
    { "stage_control", stage_control, METH_VARARGS,
      "(name, on) -> bool: N3.4, harness: a D17 negative control by name (skip_blend_gate, blend_formats_missing, "
      "sample_shading_missing, transparency_first_sample, skip_bloom_prime, bloom_same_texture, "
      "bloom_at_target_origin (ABI 27's control: the bloom grid and composite texel at the target's origin), "
      "scene_frame_surface (ABI 29's control: a turned card's scene anchored in the surface's frame, not the window's), "
      "skip_stage_release, "
      "skip_read_chain, time_defocus_draws, flush_defocus_draws, flush_defocus_before_gather, "
      "flush_defocus_between_draws, flush_defocus_after_sprites, declare_defocus_external, "
      "disable_defocus_compute_tracking (OpenGL; latter requires no compute passes), device_without_independent_blend, "
      "device_without_mesh_shader (ABI 50: VK_EXT_mesh_shader treated as not offered), "
      "device_without_upscaler_extensions (ABI 98: what the upscalers ask a device for treated as not offered), "
      "skip_mesh_reads_ready (ABI 98: no barrier before what a run's mesh stages read), "
      "device_with_one_graphics_queue (ABI 88: no uploads off the frame, compiles on another family's queues): read at the next device's "
      "creation; time_scene_passes (N5.2h: while the GPU timer is on, each surface's record is timed per unit as "
      "ScenePass figures in place of its whole Surface figure, read at the next frame); time_scene_run_parts (N5.2h, "
      "with time_scene_passes: a scene target's run as its opening, each pass, a mesh pass's depth-only first run and "
      "its end-of-pass resolves, read at the next record)); False for an unknown "
      "name. fail_allocation (texture/target sync) and fail_build (sampler/bindings/pipeline build or rebind) accept "
      "integer create-attempt ordinals (0: off), bounded by the stage limits." },
    { "scene_depth_prime_control", scene_depth_prime_control, METH_VARARGS,
      "(skip) -> None: N3.1, harness: the depth's rule C prime skipped (its negative control under synchronisation "
      "validation); False restores it." },
    { "scene_resolve_prime_control", scene_resolve_prime_control, METH_VARARGS,
      "(skip) -> None: N3.1 audit 2 (H1), harness: the resolves' prime before each run skipped (its negative control "
      "under synchronisation validation); False restores it." },
    { "scene_nearest_first_sample_control", scene_nearest_first_sample_control, METH_VARARGS,
      "(first_only) -> None: N3.1 (D14 point 10), harness: the nearest resolve takes sample 0 instead of the minimum "
      "(its negative control) in contents built after the call; False restores it." },
    { "scene_target_next_allocation", scene_target_next_allocation, METH_VARARGS,
      "((current_w, current_h), (needed_w, needed_h)) -> ((w, h), reason): D14's allocation rule (GPU-free)." },
    { "scene_target_viewport", scene_target_viewport, METH_VARARGS,
      "(y_up_in_framebuffer, (alloc_w, alloc_h), (content_w, content_h)) -> (x, y, w, h): D14's content viewport in "
      "QRhi's convention (GPU-free)." },
    { "scene_target_clamp", scene_target_clamp, METH_VARARGS,
      "([supported counts], requested) -> int: D14's sample clamp (GPU-free)." },
    { "scene_target_pass_clear", scene_target_pass_clear, METH_VARARGS,
      "(program_json, packs, samples=0) -> JSON str: N5.2h; per scene target the colour OpenGL's pass clears it to "
      "instead of its clearing draw, or null (the draw); samples 0: each declaration's own (GPU-free)." },
    { "mode_blocks", mode_blocks, METH_VARARGS,
      "(schema_json, program_json, packs, settings_json, record_bytes, card_json | None, (target_w, target_h)) -> "
      "([block bytes per pass], facts JSON str): what a generic mode uploads for this record (GPU-free); ValueError "
      "with the reason when refused (an unknown or unfilled member, a name with two owners, a field that does not "
      "fit, a value with no defined conversion)." },
    { "mode_blocks_prepare", mode_blocks_prepare, METH_VARARGS,
      "(schema_json, program_json, packs) -> capsule: retain an immutable diagnostic schema and reflected program "
      "until the last capsule reference is released (GPU-free; no renderer or global cache)." },
    { "mode_blocks_prepared", mode_blocks_prepared, METH_VARARGS,
      "(capsule, settings_json, record_bytes, card_json | None, (target_w, target_h), correction=None, "
      "with_facts=False) -> ([block bytes per pass], facts JSON str | None): the same admission and packing as "
      "mode_blocks using a prepared program; request invariant facts once after the first successful input. "
      "Arguments are positional. The capsule holds no changing settings, card, record or packed blocks." },
    { "mode_shaders_ahead", mode_shaders_ahead, METH_VARARGS,
      "(packs) -> (unpacked, held): the shaders of a program about to be given, unpacked on this thread without the "
      "interpreter's lock; a program of an item takes them from there. Held until as many programs took them as asked for "
      "them, or another program's replace them." },
    { "mode_program_unpacked_counts", mode_program_unpacked_counts, METH_VARARGS,
      "([(program_json, packs), ...]) -> [(held, unpacked)]: one item's shaders after each program's parse, and how "
      "many packs it has unpacked itself." },
    { "mode_program_layout", mode_program_layout, METH_VARARGS,
      "(program_json, packs) -> JSON str: the program's passes, blends, uv inputs, samplers and reflected blocks." },
    { "program_block_pack", program_block_pack, METH_VARARGS,
      "(qsb_bytes, block_name, values_json) -> (bytes, facts JSON str): one reflected block packed by name (GPU-free; "
      "facts: layout, unfilled); ValueError when a value is refused." },
    { "packet_reader_open", packet_reader_open, METH_VARARGS,
      "(mapping_name, config_json='', schema_json='') -> int handle: the core's reader of a frame stream on its own view "
      "of the named mapping (D1); config: expect (the stream's identity), controls (negative controls); schema: a "
      "generic mode's table admitted beside the compiled ones (N2.9). A name that does not open gives a retired reader; "
      "a mapping that is not a frame buffer raises ValueError." },
    { "packet_reader_read", packet_reader_read, METH_VARARGS,
      "(handle) -> str: the consuming read at the frame edge (nothing, accepted, torn, stale, foreign, refused, failed, "
      "retiring, retired); an accepted frame is retained and acknowledged (D2)." },
    { "packet_reader_wait_paused", packet_reader_wait_paused, METH_VARARGS,
      "(handle, timeout_ms) -> bool: the pause_in_copy hook (D1's close during copy): a read is paused inside its "
      "copy." },
    { "packet_reader_resume", packet_reader_resume, METH_VARARGS,
      "(handle) -> None: the pause_in_copy hook: the paused read goes on." },
    { "packet_reader_head", packet_reader_head, METH_VARARGS,
      "(handle) -> dict | None: the newest whole slot's head; consumes nothing (D2's head read)." },
    { "packet_reader_frame", packet_reader_frame, METH_VARARGS,
      "(handle) -> dict | None: the retained frame: its head, its record bytes and its fields decoded by the C++ table." },
    { "packet_reader_drop", packet_reader_drop, METH_VARARGS,
      "(handle) -> None: the drop edge, applied by the next read (no frame at or below the watermark comes back)." },
    { "packet_reader_retire", packet_reader_retire, METH_VARARGS,
      "(handle) -> None: retiring, at once; no copy starts after it (D1)." },
    { "packet_reader_release", packet_reader_release, METH_VARARGS,
      "(handle) -> None: the retire job: the retained frame and the reader's pin on its view go; retired." },
    { "packet_reader_state", packet_reader_state, METH_VARARGS,
      "(handle) -> JSON str: state, counters, the refusal, the liveness block (copies started and finished)." },
    { "packet_reader_close", packet_reader_close, METH_VARARGS,
      "(handle) -> JSON str: retires, releases and forgets the reader; its last state." },
    { "packet_reader_live", packet_reader_live, METH_NOARGS,
      "() -> JSON str: packet readers alive, views mapped, handles (lifecycle proofs)." },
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
    { "backdrop_levels", backdrop_levels, METH_VARARGS,
      "(handle) -> [(name, width, height, rgba bytes)] or None: the last readback's levels, once complete (taken)." },
    { "backdrop_state", backdrop_state, METH_VARARGS,
      "(handle) -> JSON str: parked, dimming, the node's last sync and the pyramid (builds, clears, reason, sizes)." },
    { "backdrop_destroy", backdrop_destroy, METH_VARARGS,
      "(handle) -> bool: deletes the item (its node and pyramid go on the render thread)." },
    { "backdrop_pyramid_sizes", backdrop_pyramid_sizes, METH_VARARGS,
      "(width, height) -> JSON str: the level sizes of a window (the Python pyramid_sizes) and the level names." },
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
    if (PyModule_AddIntConstant(module, "ABI", SRPSS_NATIVE_CORE_ABI) < 0
        || PyModule_AddStringConstant(module, "QT_VERSION", QT_VERSION_STR) < 0
        || PyModule_AddStringConstant(module, "__version__", SRPSS_NATIVE_CORE_VERSION) < 0) {
        Py_DECREF(module);
        return nullptr;
    }
    return module;
}
