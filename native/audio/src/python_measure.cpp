// The one pass over a song as Python has it. The thread that asks waits for it, and Python's lock is free meanwhile.
#include "python_measure.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstring>
#include <exception>
#include <memory>
#include <string>
#include <vector>

#include "io/behind.h"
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

PyObject *beatsOf(const BeatMap &map)
{
    if (map.beats.empty())
        Py_RETURN_NONE;
    std::vector<uint32_t> times;
    std::vector<uint8_t> places, clear;
    for (const BeatMap::Beat &beat : map.beats) {
        times.push_back(uint32_t(std::lround(beat.second * 1e4)));
        places.push_back(uint8_t(beat.place));
        clear.push_back(uint8_t(std::lround(std::clamp(beat.clear / BeatMap::kClear * 128.0, 0.0, 255.0))));
    }
    std::vector<uint32_t> pulse;
    for (const double second : map.pulse)
        pulse.push_back(uint32_t(std::lround(second * 1e4)));
    return Py_BuildValue("{s:N,s:N,s:N,s:i,s:N,s:d,s:N}", "times", bytesOf(times.data(), times.size() * sizeof(uint32_t)), "places",
                         bytesOf(places.data(), places.size()), "clear", bytesOf(clear.data(), clear.size()), "bar", map.bar, "sure",
                         PyBool_FromLong(map.sure), "speed", map.speed, "pulse", bytesOf(pulse.data(), pulse.size() * sizeof(uint32_t)));
}

PyObject *run(PyObject *self, PyObject *)
{
    Pass &pass = held<Pass>(self);
    std::optional<Measurement> found;
    bool isBehind = false;
    uint64_t taken = 0;
    try {
        const Unlocked unlocked;
        isBehind = behind([&] {
            Reason reason;
            if (const std::unique_ptr<Reader> reader = openFile(pass.path, pass.stop, reason)) {
                found = measure(*reader, pass.places, pass.stop);
                taken = reader->taken();
            } else if (!pass.stop.load()) {
                found.emplace().waveform.resize(pass.places * 2);
                found->trouble = std::move(reason);
            }
        });
    } catch (const std::exception &error) {
        PyErr_SetString(PyExc_RuntimeError, error.what());
        return nullptr;
    }
    if (!found)
        Py_RETURN_NONE;
    const Measurement &is = *found;
    static_assert(sizeof(LoudnessCounts) == 4000);
    return Py_BuildValue("{s:N,s:d,s:d,s:N,s:N,s:N,s:N,s:N,s:N,s:L,s:N,s:s,s:s,s:N,s:s,s:s,s:i,s:N,s:K}", "loudness", numberOrNone(is.loudness), "peak", is.peak,
                         "mixture", is.mixture, "blocks", bytesOf(is.counts.data(), sizeof(is.counts)), "waveform",
                         bytesOf(is.waveform.data(), is.waveform.size()), "line",
                         bytesOf(is.line.data(), is.line.size()), "voice",
                         bytesOf(is.voice.data(), is.voice.size()), "beats", beatsOf(is.beats), "hash", hexOf(is.packets), "frames",
                         static_cast<long long>(is.frames), "format", formatOf(is.format), "codec",
                         is.format.rate ? codecName(is.codec) : "", "not_played", notPlayed(is.narrow), "gaps", listOf(is.gaps, gapOf), "fault",
                         faultName(is.trouble.fault), "reason", is.trouble.text.c_str(), "measured_by", kMeasuredBy, "behind",
                         PyBool_FromLong(isBehind), "read", static_cast<unsigned long long>(taken));
}

PyObject *stop(PyObject *self, PyObject *)
{
    held<Pass>(self).stop.store(true);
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
    } else if ((self = holderOf<Pass>(type, path))) {
        held<Pass>(self).places = places;
    }
    Py_XDECREF(path);
    return self;
}

PyMethodDef methods[] = {
    { "run", run, METH_NOARGS,
      "run() -> dict or None: goes through the song and waits for that without Python's lock. The work stands back\n"
      "behind all other threads, so that no sound and no picture waits for it. None: it was stopped. RuntimeError: the\n"
      "system has no memory or no thread for it now, and another time may be better.\n"
      "- loudness: of the whole song in LUFS (EBU R 128). None: no part of it is loud enough to have one;\n"
      "- peak: its highest value, between the samples too, full scale being 1; mixture: the same when it is played on two\n"
      "  speakers. command() takes these three, the line and the voice as `measured`;\n"
      "- blocks: 4000 bytes for album_loudness(). Most of them are 0, so they pack well;\n"
      "- waveform: for every place, from the beginning to the end, the lowest and the highest value: two signed bytes, in\n"
      "  127ths of `peak`. A song that breaks off is silent behind that;\n"
      "- line: two bytes for every half second, how loud it is and how high it goes: -70 LUFS, or dB of full scale, and 0.3\n"
      "  for each step. 0 is silence. Night Mode is planned from it;\n"
      "- voice: two bytes for every fiftieth of a second, how high the leading voice sings, in steps of a 72nd of an octave from\n"
      "  90 Hz on, and how surely somebody does. 0 is nobody. Voice Boost goes by it;\n"
      "- beats: None: it has none that anybody would tap to, or lasts an hour and more. Else times: when each beat is, four\n"
      "  bytes, in ten-thousandths of a second; places: where it is in its bar, from 0 on, a byte; clear: how far it stands\n"
      "  out from what is between the beats, a byte, clearly heard from 128 on. That is not how likely it is right, and nobody\n"
      "  may weigh by it as if it were; bar: beats in one; speed: 0 to 1, how far half or double the speed is from being as\n"
      "  likely, which is no sure sign; pulse: like times, but never slower than 72 a\n"
      "  minute nor as fast as 144: the same at half and at double the speed. Where the song does not bear the beats out\n"
      "  it has none, and a gap says that nobody knows; sure: whether the pulse is to be relied on wherever there is one;\n"
      "- hash: of its packets, 32 letters. Another name or other tags change nothing of it;\n"
      "- frames, format, codec, not_played, gaps: as state() of an engine has them;\n"
      "- measured_by: a number to be kept with the others. When runtime_info() has a higher one the song is measured again;\n"
      "- behind: whether it did stand back. False: the system did not allow it, so more of it waits until nothing plays;\n"
      "- read: how many bytes of the file that took;\n"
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
    { Py_tp_dealloc, reinterpret_cast<void *>(letGo<Pass>) },
    { Py_tp_methods, methods },
    { 0, nullptr }
};

PyType_Spec spec = { SRPSS_AUDIO_MODULE_NAME ".Measure", int(sizeof(Holder<Pass>)), 0, Py_TPFLAGS_DEFAULT, slots };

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

bool addMeasure(PyObject *module) { return addType(module, "Measure", spec); }

} // namespace srpss_audio
