// The one pass over a song as Python has it. It works on the thread that asks, and Python's lock is free meanwhile.
#include "python_measure.h"

#include <atomic>
#include <cstring>
#include <exception>
#include <memory>
#include <string>

#include "measure.h"
#include "python_values.h"

namespace srpss_audio {

namespace {

constexpr unsigned int kMostPlaces = 100000;

struct Pass {
    std::string path;
    size_t places = 0;
    std::atomic<bool> stop { false };
};

struct MeasureObject {
    PyObject_HEAD
    Pass *pass;
};

Pass &passOf(PyObject *self) { return *reinterpret_cast<MeasureObject *>(self)->pass; }

PyObject *numberOrNone(const std::optional<double> &value)
{
    if (value)
        return PyFloat_FromDouble(*value);
    Py_RETURN_NONE;
}

PyObject *hexOf(const Digest::Value &value)
{
    std::string text;
    for (const uint8_t byte : value)
        text += "0123456789abcdef"[byte >> 4], text += "0123456789abcdef"[byte & 15];
    return PyUnicode_FromString(text.c_str());
}

PyObject *bytesOf(const void *data, size_t count) { return PyBytes_FromStringAndSize(static_cast<const char *>(data), Py_ssize_t(count)); }

PyObject *run(PyObject *self, PyObject *)
{
    Pass &pass = passOf(self);
    std::optional<Measurement> found;
    try {
        const Unlocked unlocked;
        Reason reason;
        if (const std::unique_ptr<Reader> reader = openFile(pass.path, reason)) {
            found = measure(*reader, pass.places, pass.stop);
        } else {
            found.emplace().waveform.resize(pass.places * 2);
            found->trouble = std::move(reason);
        }
    } catch (const std::exception &error) {
        PyErr_SetString(PyExc_RuntimeError, error.what());
        return nullptr;
    }
    if (!found)
        Py_RETURN_NONE;
    const Measurement &is = *found;
    static_assert(sizeof(LoudnessCounts) == 4000);
    return Py_BuildValue("{s:N,s:d,s:d,s:N,s:N,s:N,s:N,s:L,s:N,s:s,s:s,s:N,s:s,s:s,s:i}", "loudness", numberOrNone(is.loudness), "peak", is.peak,
                         "mixture", is.mixture, "blocks", bytesOf(is.counts.data(), sizeof(is.counts)), "waveform",
                         bytesOf(is.waveform.data(), is.waveform.size()), "line",
                         bytesOf(is.line.data(), is.line.size()), "hash", hexOf(is.packets), "frames",
                         static_cast<long long>(is.frames), "format", formatOf(is.format), "codec",
                         is.format.rate ? codecName(is.codec) : "", "not_played", notPlayed(is.narrow), "gaps", listOf(is.gaps, gapOf), "fault",
                         faultName(is.trouble.fault), "reason", is.trouble.text.c_str(), "measured_by", kMeasuredBy);
}

PyObject *stop(PyObject *self, PyObject *)
{
    passOf(self).stop.store(true);
    Py_RETURN_NONE;
}

PyObject *create(PyTypeObject *type, PyObject *args, PyObject *names)
{
    static const char *known[] = { "path", "places", nullptr };
    PyObject *path = nullptr; // the name as the system has it, so that every file can be named
    unsigned int places = 1000;
    if (!PyArg_ParseTupleAndKeywords(args, names, "O&|I:Measure", const_cast<char **>(known), PyUnicode_FSConverter, &path, &places))
        return nullptr;
    PyObject *self = nullptr;
    if (places == 0 || places > kMostPlaces) {
        PyErr_SetString(PyExc_ValueError, "a waveform has 1 to 100000 places");
    } else {
        const auto allocate = reinterpret_cast<allocfunc>(PyType_GetSlot(type, Py_tp_alloc));
        self = allocate(type, 0);
    }
    if (self) {
        try {
            auto pass = std::make_unique<Pass>();
            pass->path.assign(PyBytes_AsString(path), size_t(PyBytes_Size(path)));
            pass->places = places;
            reinterpret_cast<MeasureObject *>(self)->pass = pass.release();
        } catch (const std::exception &error) {
            PyErr_SetString(PyExc_RuntimeError, error.what());
            Py_CLEAR(self);
        }
    }
    Py_XDECREF(path);
    return self;
}

void destroy(PyObject *self)
{
    PyTypeObject *type = Py_TYPE(self);
    delete reinterpret_cast<MeasureObject *>(self)->pass;
    const auto release = reinterpret_cast<freefunc>(PyType_GetSlot(type, Py_tp_free));
    release(self);
    Py_DECREF(type);
}

PyMethodDef methods[] = {
    { "run", run, METH_NOARGS,
      "run() -> dict or None: goes through the song, on this thread and without Python's lock. None: it was stopped.\n"
      "- loudness: of the whole song in LUFS (EBU R 128). None: no part of it is loud enough to have one;\n"
      "- peak: its highest value, between the samples too, full scale being 1; mixture: the same when it is played on two\n"
      "  speakers. command() takes these three and the line as `measured`;\n"
      "- blocks: 4000 bytes for album_loudness(). Most of them are 0, so they pack well;\n"
      "- waveform: for every place, from the beginning to the end, the lowest and the highest value: two signed bytes, in\n"
      "  127ths of `peak`. A song that breaks off is silent behind that;\n"
      "- line: two bytes for every half second, how loud it is and how high it goes: -70 LUFS, or dB of full scale, and 0.3\n"
      "  for each step. 0 is silence. Night Mode is planned from it;\n"
      "- hash: of its packets, 32 letters. Another name or other tags change nothing of it;\n"
      "- frames, format, codec, not_played, gaps: as state() of an engine has them;\n"
      "- measured_by: a number to be kept with the others. When runtime_info() has a higher one the song is measured again;\n"
      "- fault and reason: why this is not all of the song, or, with a rate of 0, nothing of it. Else both are ''." },
    { "stop", stop, METH_NOARGS, "stop(): run() ends with None at once, or as soon as it begins. For any thread." },
    { nullptr, nullptr, 0, nullptr }
};

PyType_Slot slots[] = {
    { Py_tp_doc, const_cast<char *>(
        "Measure(path, places=1000): one pass over a song, which finds out everything there is to know of its sound. It is\n"
        "unpacked once, as it is played, with all its parts and with silence where the file is damaged. No engine and no\n"
        "device is needed. places: how many the waveform has.") },
    { Py_tp_new, reinterpret_cast<void *>(create) },
    { Py_tp_dealloc, reinterpret_cast<void *>(destroy) },
    { Py_tp_methods, methods },
    { 0, nullptr }
};

PyType_Spec spec = { SRPSS_AUDIO_MODULE_NAME ".Measure", int(sizeof(MeasureObject)), 0, Py_TPFLAGS_DEFAULT, slots };

} // namespace

const char *const kAlbumLoudnessDoc =
    "album_loudness([blocks, ...]) -> float or None: the loudness in LUFS of all these songs as if they were one, from the\n"
    "blocks that Measure.run() gave for each. None: none of them is loud enough to have one.";

PyObject *albumLoudness(PyObject *, PyObject *blocks)
{
    LoudnessCounts all {};
    const Py_ssize_t songs = PySequence_Size(blocks);
    for (Py_ssize_t i = 0; i < songs; ++i) {
        PyObject *item = PySequence_GetItem(blocks, i);
        char *bytes = nullptr;
        Py_ssize_t count = 0;
        LoudnessCounts one;
        const bool good = item && PyBytes_AsStringAndSize(item, &bytes, &count) == 0 && count == Py_ssize_t(sizeof(one));
        if (good)
            std::memcpy(one.data(), bytes, sizeof(one));
        Py_XDECREF(item);
        if (!good) {
            if (!PyErr_Occurred())
                PyErr_SetString(PyExc_ValueError, "the blocks of a song are 4000 bytes");
            return nullptr;
        }
        for (size_t k = 0; k < all.size(); ++k)
            all[k] += one[k];
    }
    return songs < 0 ? nullptr : numberOrNone(loudnessOf(all));
}

bool addMeasure(PyObject *module)
{
    PyObject *type = PyType_FromSpec(&spec);
    if (!type)
        return false;
    const int result = PyModule_AddObjectRef(module, "Measure", type);
    Py_DECREF(type);
    return result == 0;
}

} // namespace srpss_audio
