#pragma once

// What all of the module's Python types say in the same way.
#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include <iterator>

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

inline PyObject *flag(bool value) { return PyBool_FromLong(value); }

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
