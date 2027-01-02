// The audio core of the music player (_srpss_audio_core), a CPython extension module on the stable ABI. It has no Qt.
// Design: Docs/Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md. Its Python importers are core/audio/core_module.py and,
// for the player, smp/audio/loader.py.
//
// The same sources make two more modules. With SRPSS_AUDIO_LISTENER it is the test player's own, _srpss_audio_listener:
// there, and only there, somebody's press on Play opens a device. With SRPSS_AUDIO_APP_SOUND it is _srpss_app_sound, which
// the products carry: there, and only there, an app plays its own short sounds.
//
// The module keeps no global object that owns a thread or a device: whatever is still open when the process ends must not
// be waited for from a static destructor, where every other thread is gone already.
#include "python_engine.h"

#include "abi.h"
#include "compiler.h"
#include "measure.h"
#include "probe.h"
#include "python_measure.h"
#include "python_probe.h"

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

#include <vector>
#else
#include <dlfcn.h>
#endif

#define SRPSS_JOINED(a, b) a##b
#define SRPSS_ENTRY(name) SRPSS_JOINED(PyInit_, name)

namespace {

#if defined(SRPSS_AUDIO_LISTENER)
constexpr srpss_audio::Roads kRoads { srpss_audio::listenersRoad, nullptr };
#elif defined(SRPSS_AUDIO_APP_SOUND)
constexpr srpss_audio::Roads kRoads { nullptr, srpss_audio::appsRoad };
#else
constexpr srpss_audio::Roads kRoads {};
#endif

// Puts value into dict and drops our reference. False with a Python error set when either failed.
bool put(PyObject *dict, const char *key, PyObject *value)
{
    if (!value)
        return false;
    const int result = PyDict_SetItemString(dict, key, value);
    Py_DECREF(value);
    return result == 0;
}

// The file this module was loaded from.
PyObject *modulePath()
{
#ifdef _WIN32
    HMODULE module = nullptr;
    if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                            reinterpret_cast<LPCWSTR>(&modulePath), &module))
        return PyErr_SetFromWindowsErr(0);
    std::vector<wchar_t> path(32768); // the longest path Windows has
    const DWORD length = GetModuleFileNameW(module, path.data(), DWORD(path.size()));
    if (length == 0)
        return PyErr_SetFromWindowsErr(0);
    return PyUnicode_FromWideChar(path.data(), Py_ssize_t(length));
#else
    Dl_info info = {};
    if (!dladdr(reinterpret_cast<const void *>(&modulePath), &info) || !info.dli_fname) {
        PyErr_SetString(PyExc_RuntimeError, "the audio core cannot find its own file");
        return nullptr;
    }
    return PyUnicode_DecodeFSDefault(info.dli_fname);
#endif
}

PyObject *compilerInfo()
{
    return Py_BuildValue("{s:s,s:i}", "id", SRPSS_COMPILER, "version", SRPSS_COMPILER_VERSION);
}

PyObject *runtime_info(PyObject *, PyObject *)
{
    PyObject *info = PyDict_New();
    if (!info)
        return nullptr;
#ifdef _WIN32
    const char *platform = "windows";
#else
    const char *platform = "linux";
#endif
    if (put(info, "module", PyUnicode_FromString(SRPSS_AUDIO_MODULE_NAME))
        && put(info, "version", PyUnicode_FromString(SRPSS_AUDIO_CORE_VERSION))
        && put(info, "abi", PyLong_FromLong(SRPSS_AUDIO_CORE_ABI))
        && put(info, "measured_by", PyLong_FromLong(srpss_audio::kMeasuredBy))
        && put(info, "read_by", PyLong_FromLong(srpss_audio::kReadBy))
        && put(info, "py_limited_api", PyLong_FromLong(Py_LIMITED_API))
        && put(info, "platform", PyUnicode_FromString(platform))
        && put(info, "architecture", PyUnicode_FromString("x86_64")) && put(info, "compiler", compilerInfo())
        && put(info, "module_path", modulePath()))
        return info;
    Py_DECREF(info);
    return nullptr;
}

PyMethodDef methods[] = {
    { "runtime_info", runtime_info, METH_NOARGS,
      "() -> dict: what this module is: its version, ABI, Python API, system, compiler and file, and by which way it\n"
      "measures songs and reads files (measured_by, see Measure.run, and read_by, see Probe.run)." },
    { "album_loudness", srpss_audio::albumLoudness, METH_O, srpss_audio::kAlbumLoudnessDoc },
    { nullptr, nullptr, 0, nullptr }
};

PyModuleDef moduleDef = {
    PyModuleDef_HEAD_INIT, SRPSS_AUDIO_MODULE_NAME,
    "The audio core of the SRPSS music player (imported only by core.audio.core_module).", -1, methods,
    nullptr, nullptr, nullptr, nullptr
};

} // namespace

PyMODINIT_FUNC SRPSS_ENTRY(SRPSS_AUDIO_MODULE)(void)
{
    PyObject *module = PyModule_Create(&moduleDef);
    if (module && !(srpss_audio::addEngine(module, kRoads) && srpss_audio::addMeasure(module) && srpss_audio::addProbe(module)))
        Py_CLEAR(module);
    return module;
}
