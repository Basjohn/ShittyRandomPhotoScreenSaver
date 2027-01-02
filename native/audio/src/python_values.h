#pragma once

// What all of the module's Python types say and do in the same way.
#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include <exception>
#include <iterator>
#include <memory>

#include "track.h"

namespace srpss_audio {

// Python's lock given back for as long as this lives.
class Unlocked {
public:
    Unlocked() : state_(PyEval_SaveThread()) { }
    ~Unlocked() { PyEval_RestoreThread(state_); }
    Unlocked(const Unlocked &) = delete;
    Unlocked &operator=(const Unlocked &) = delete;

private:
    PyThreadState *state_;
};

// A Python object around one thing of ours that works on a file.
template <typename Thing>
struct Holder {
    PyObject_HEAD
    Thing *thing;
};

template <typename Thing>
Thing &held(PyObject *self)
{
    return *reinterpret_cast<Holder<Thing> *>(self)->thing;
}

// A new one of this type. `path`: bytes, the file's name as the system has it. Null with a Python error set when that failed.
template <typename Thing>
PyObject *holderOf(PyTypeObject *type, PyObject *path)
{
    const auto allocate = reinterpret_cast<allocfunc>(PyType_GetSlot(type, Py_tp_alloc));
    PyObject *self = allocate(type, 0);
    if (self) {
        try {
            auto thing = std::make_unique<Thing>();
            thing->path.assign(PyBytes_AsString(path), size_t(PyBytes_Size(path)));
            reinterpret_cast<Holder<Thing> *>(self)->thing = thing.release();
        } catch (const std::exception &error) {
            PyErr_SetString(PyExc_RuntimeError, error.what());
            Py_CLEAR(self);
        }
    }
    return self;
}

// Py_tp_dealloc of such a type.
template <typename Thing>
void letGo(PyObject *self)
{
    PyTypeObject *type = Py_TYPE(self);
    delete reinterpret_cast<Holder<Thing> *>(self)->thing;
    const auto release = reinterpret_cast<freefunc>(PyType_GetSlot(type, Py_tp_free));
    release(self);
    Py_DECREF(type);
}

// Puts a type into the module. False with a Python error set when that failed.
inline bool addType(PyObject *module, const char *name, PyType_Spec &spec)
{
    PyObject *type = PyType_FromSpec(&spec);
    if (!type)
        return false;
    const int result = PyModule_AddObjectRef(module, name, type);
    Py_DECREF(type);
    return result == 0;
}

inline PyObject *flag(bool value) { return PyBool_FromLong(value); }

inline PyObject *bytesOf(const void *data, size_t count) { return PyBytes_FromStringAndSize(static_cast<const char *>(data), Py_ssize_t(count)); }

inline PyObject *formatOf(const Format &format)
{
    static constexpr const char *kTypes[] = { "s16", "s32", "f32", "f64" };
    return Py_BuildValue("{s:I,s:I,s:I,s:s,s:I}", "rate", format.rate, "channels", format.channels, "layout", format.layout,
                         "type", kTypes[size_t(format.type)], "bits", format.bits);
}

inline const char *codecName(CodecId codec)
{
    static constexpr const char *kCodecs[] = { "pcm", "flac", "mp3", "opus", "vorbis", "alac", "wavpack", "aac", "ape" };
    static_assert(std::size(kCodecs) == size_t(CodecId::Ape) + 1);
    return kCodecs[size_t(codec)];
}

// Who says how loud a song is.
inline const char *sourceName(Loudness::Source source)
{
    static constexpr const char *kSources[] = { "", "measured", "lame", "sound_check", "loudness_box", "broadcast", "volume_frame",
                                                "replaygain", "r128" };
    static_assert(std::size(kSources) == size_t(Loudness::Source::R128) + 1);
    return kSources[size_t(source)];
}

// What of a song's sound is there and is not played.
inline const char *notPlayed(bool narrow) { return narrow ? "width" : ""; }

// A list of what `each` makes of every item.
template <typename Items, typename Each>
PyObject *listOf(const Items &items, Each each)
{
    PyObject *list = PyList_New(0);
    for (const auto &item : items) {
        PyObject *value = list ? each(item) : nullptr;
        if (!value || PyList_Append(list, value) != 0)
            Py_CLEAR(list);
        Py_XDECREF(value);
    }
    return list;
}

inline PyObject *gapOf(const Gap &gap)
{
    return Py_BuildValue("(LLN)", static_cast<long long>(gap.frame), static_cast<long long>(gap.frames), flag(gap.exact));
}

} // namespace srpss_audio
