// The engine as Python has it: commands in, one state out. It decides nothing. While the core waits, Python's lock is free,
// and no thread of the core ever takes it.
#include "python_engine.h"

#include <chrono>
#include <cmath>
#include <exception>
#include <memory>
#include <new>
#include <string>
#include <tuple>

#include "device/device_output.h"
#include "engine/engine.h"
#include "io/reader.h"
#include "python_values.h"

namespace srpss_audio {

namespace {

Roads roadsOf; // this module's
constexpr std::chrono::milliseconds kPatience { 250 }; // of the end: the fade, what the device holds, and some more

// The sound stays in memory. A consent leads to a device, and so does a road, in the module that has it.
struct Player {
    Player(const Format &fixed, bool alone) : memory(new MemoryOutput(fixed, false, alone)), output(memory) { }
    Player(std::unique_ptr<Devices> devices, Consent consent)
        : output(std::make_unique<DeviceOutput>(std::move(devices), std::move(consent)))
    {
    }
    explicit Player(Road road)
        : press(std::move(road.press)),
          output(std::make_unique<DeviceOutput>(std::move(road.devices), std::nullopt, road.volume, road.alone))
    {
    }

    MemoryOutput *const memory = nullptr;
    const std::function<void()> press {};
    const std::unique_ptr<Output> output;
    Engine engine { *output, memory ? std::chrono::milliseconds(0) : kPatience };
};

struct EngineObject {
    PyObject_HEAD
    std::shared_ptr<Player> player; // null: closed
};

// Runs a method on the open engine. No C++ exception gets into Python's own code.
template <typename Work>
PyObject *with(PyObject *self, Work work)
{
    const std::shared_ptr<Player> player = reinterpret_cast<EngineObject *>(self)->player;
    if (!player) {
        PyErr_SetString(PyExc_RuntimeError, "this engine is closed");
        return nullptr;
    }
    try {
        return work(*player);
    } catch (const std::exception &error) {
        PyErr_SetString(PyExc_RuntimeError, error.what());
        return nullptr;
    }
}

PyObject *resultOf(const Result &result)
{
    static constexpr const char *kKinds[] = { "done", "refused", "track_ended", "track_failed", "output_failed" };
    return Py_BuildValue("{s:K,s:s,s:K,s:s,s:s}", "serial", static_cast<unsigned long long>(result.serial), "kind",
                         kKinds[size_t(result.kind)], "of", static_cast<unsigned long long>(result.of), "fault",
                         faultName(result.reason.fault), "reason", result.reason.text.c_str());
}

PyObject *segmentOf(const Segment &segment)
{
    return Py_BuildValue("(LKLI)", static_cast<long long>(segment.sound), static_cast<unsigned long long>(segment.track),
                         static_cast<long long>(segment.frame), segment.rate);
}

PyObject *clockOf(const Clock &clock)
{
    return Py_BuildValue("{s:I,s:I,s:d,s:L,s:L,s:L,s:L,s:(ddLL)}", "stream", clock.stream, "rate", clock.rate, "pace", clock.pace,
                         "frame", static_cast<long long>(clock.frame), "heard", static_cast<long long>(clock.heard), "since",
                         static_cast<long long>(clock.since), "until", static_cast<long long>(clock.until), "fade",
                         clock.fade.from, clock.fade.to, static_cast<long long>(clock.fade.begins),
                         static_cast<long long>(clock.fade.frames));
}

PyObject *endpointOf(const Endpoint &endpoint)
{
    return Py_BuildValue("(ssN)", endpoint.id.c_str(), endpoint.name.c_str(), flag(endpoint.raw));
}

PyObject *deviceOf(const State &now)
{
    const OutputState &output = now.output;
    return Py_BuildValue("{s:s,s:s,s:N,s:N,s:s,s:s,s:N,s:s,s:K,s:L,s:N,s:N,s:i}", "id", output.device.c_str(), "name", output.name.c_str(),
                         "alone", flag(output.alone), "raw", flag(output.raw), "effects", output.effects.c_str(), "naming", output.naming.c_str(), "ready", flag(output.ready), "trouble", output.trouble.text.c_str(), "gaps",
                         static_cast<unsigned long long>(output.gaps), "delay", static_cast<long long>(output.delay), "all",
                         listOf(output.devices, endpointOf), "known", flag(now.known), "later", now.later);
}

// What a word means. False: nothing, and Python has the error.
template <typename Meaning, size_t kCount>
bool meant(const char *word, const char *const (&words)[kCount], const char *what, Meaning &meaning)
{
    for (size_t i = 0; i < kCount; ++i)
        if (std::string(words[i]) == word) {
            meaning = Meaning(i);
            return true;
        }
    PyErr_Format(PyExc_ValueError, "there is no %s %s", what, word);
    return false;
}

constexpr const char *kLevelings[] = { "off", "track", "album" };
constexpr const char *kJoins[] = { "gapless", "fade", "crossfade" };

PyObject *wishesOf(const Wishes &wishes)
{
    return Py_BuildValue("{s:s,s:d,s:s,s:d,s:N,s:N}", "gain", kLevelings[size_t(wishes.leveling)], "preamp", wishes.more, "join",
                         kJoins[size_t(wishes.join)], "seconds", wishes.seconds, "night", flag(wishes.night), "voice",
                         flag(wishes.voice));
}

PyObject *gainOf(const Gain &gain)
{
    static constexpr const char *kLimits[] = { "", "peak", "unknown_peak", "speakers", "most" };
    return Py_BuildValue("{s:s,s:N,s:d,s:d,s:s}", "source", sourceName(gain.source), "album", flag(gain.album), "asked",
                         gain.asked, "given", gain.given, "limit", kLimits[size_t(gain.limit)]);
}

// The entries of a dict as the arguments of a call. False: Python has the error, which names `what` it should be.
template <typename... Into>
bool entriesOf(PyObject *record, const char *what, const char *kinds, const char *const *known, Into *...into)
{
    if (!PyDict_Check(record)) {
        PyErr_Format(PyExc_TypeError, "%s is a dict", what);
        return false;
    }
    PyObject *nothing = PyTuple_New(0);
    const bool read = nothing && PyArg_ParseTupleAndKeywords(nothing, record, kinds, const_cast<char **>(known), into...);
    Py_XDECREF(nothing);
    return read;
}

// Hands `each` every item of a list, as long as it says true. False: Python has the error.
template <typename Each>
bool everyOf(PyObject *list, Each each)
{
    if (!list)
        return true;
    const Py_ssize_t count = PySequence_Size(list);
    for (Py_ssize_t i = 0; i < count; ++i) {
        PyObject *item = PySequence_GetItem(list, i);
        const bool good = item && each(item);
        Py_XDECREF(item);
        if (!good)
            return false;
    }
    return count >= 0;
}

bool equalizingOf(PyObject *record, Equalizing &wish)
{
    static const char *const known[] = { "sliders", "bands", "pregain", nullptr };
    static const char *const ofBand[] = { "kind", "frequency", "gain", "width", nullptr };
    static constexpr const char *kKinds[] = { "bell", "low_shelf", "high_shelf" };
    PyObject *sliders = nullptr, *bands = nullptr, *pregain = Py_None;
    if (!entriesOf(record, "an equalizer", "|OOO:equalizer", known, &sliders, &bands, &pregain))
        return false;
    const auto number = [](PyObject *value, double &is) {
        is = PyFloat_AsDouble(value);
        return is != -1.0 || !PyErr_Occurred();
    };
    if (double is = 0.0; pregain != Py_None) {
        if (!number(pregain, is))
            return false;
        wish.pregain = is;
    }
    return everyOf(sliders, [&](PyObject *value) { return number(value, wish.sliders.emplace_back()); })
        && everyOf(bands, [&](PyObject *value) {
               Band &band = wish.bands.emplace_back();
               const char *kind = nullptr;
               return entriesOf(value, "a band", "sddd:band", ofBand, &kind, &band.frequency, &band.gain, &band.width)
                   && meant(kind, kKinds, "band", band.kind);
           });
}

// The speakers' names, in the order of their bits.
constexpr const char *kSpeakers[Room::kPlaces] = { "front_left", "front_right", "center", "bass", "back_left", "back_right",
                                                   "left_of_center", "right_of_center", "back_center", "side_left", "side_right" };

bool roomOf(PyObject *record, Room &room)
{
    static const char *const known[] = { "kind", "places", "crossover", "boosted", "upmix", "balance", "crossfeed", "mono", "swapped",
                                         nullptr };
    static const char *const ofPlace[] = { "level", "distance", "there", nullptr };
    static constexpr const char *kKinds[] = { "", "headphones", "stereo", "2.1", "4.0", "5.1", "7.1" };
    static constexpr const char *kUpmixes[] = { "off", "everywhere", "surround" };
    const char *kind = kKinds[0], *upmix = kUpmixes[0];
    PyObject *places = nullptr;
    int boosted = 0, mono = 0, swapped = 0;
    if (!entriesOf(record, "a record of speakers", "|sOdpsddpp:speakers", known, &kind, &places, &room.crossover, &boosted, &upmix,
                   &room.balance, &room.crossfeed, &mono, &swapped)
        || !meant(kind, kKinds, "arrangement of speakers", room.kind) || !meant(upmix, kUpmixes, "upmix", room.upmix))
        return false;
    room.boosted = boosted != 0, room.mono = mono != 0, room.swapped = swapped != 0;
    if (places && !PyDict_Check(places)) {
        PyErr_SetString(PyExc_TypeError, "the places of speakers are a dict");
        return false;
    }
    PyObject *name = nullptr, *value = nullptr;
    for (Py_ssize_t at = 0; places && PyDict_Next(places, &at, &name, &value);) {
        PyObject *bytes = PyUnicode_AsUTF8String(name);
        size_t which = 0;
        const bool good = bytes && meant(PyBytes_AsString(bytes), kSpeakers, "speaker", which);
        Py_XDECREF(bytes);
        if (!good)
            return false;
        Room::Place &place = room.places[which];
        int there = 1;
        if (!entriesOf(value, "a speaker", "|ddp:speaker", ofPlace, &place.level, &place.distance, &there))
            return false;
        place.there = there != 0;
    }
    return true;
}

// What Measure.run() has found out of a song: as the gain a tag would have, and the two lines as they are.
bool measuredOf(PyObject *record, Loudness &measured, std::vector<uint8_t> &line, std::vector<uint8_t> &voice)
{
    static const char *const known[] = { "loudness", "peak", "mixture", "album", "album_peak", "line", "voice", nullptr };
    PyObject *loudness = Py_None, *album = Py_None, *halves = Py_None, *sung = Py_None;
    if (!entriesOf(record, "what was measured", "|OddOdOO:measured", known, &loudness, &measured.track.peak, &measured.mixture, &album,
                   &measured.album.peak, &halves, &sung))
        return false;
    for (const auto &[given, into, what] : { std::tuple { halves, &line, "a loudness line has two bytes for every half second" },
                                             std::tuple { sung, &voice, "a voice's line has two bytes for every fiftieth of a second" } }) {
        if (given == Py_None)
            continue;
        char *bytes = nullptr;
        Py_ssize_t count = 0;
        if (PyBytes_AsStringAndSize(given, &bytes, &count) != 0)
            return false;
        if (count % 2 != 0) {
            PyErr_SetString(PyExc_ValueError, what);
            return false;
        }
        const auto *const first = reinterpret_cast<const uint8_t *>(bytes);
        into->assign(first, first + count);
    }
    for (const auto &[value, level] : { std::pair { loudness, &measured.track }, std::pair { album, &measured.album } }) {
        const double is = value == Py_None ? -18.0 : PyFloat_AsDouble(value);
        if (is == -1.0 && PyErr_Occurred())
            return false;
        if (!std::isfinite(is)) {
            PyErr_SetString(PyExc_ValueError, "a loudness is None or a number in LUFS");
            return false;
        }
        if (value != Py_None)
            level->note(Loudness::Source::Measured, -18.0 - is);
    }
    for (const double highest : { measured.track.peak, measured.album.peak, measured.mixture })
        if (!std::isfinite(highest) || highest < 0.0) {
            PyErr_SetString(PyExc_ValueError, "a highest value is a number from 0 on, and 0 if nobody knows it");
            return false;
        }
    return true;
}

// What holds for one device. Whatever its numbers are, the core looks at all rows together and refuses all or none.
bool rowOf(PyObject *record, DeviceRow &row)
{
    static const char *const known[] = { "device", "volume", "raw", "alone", "speakers", "later", nullptr };
    const char *device = "";
    PyObject *speakers = Py_None;
    int raw = 0, alone = 0;
    row.volume = -1.0; // refused, so that it cannot be forgotten
    if (!entriesOf(record, "what holds for a device", "|sdppOi:device", known, &device, &row.volume, &raw, &alone, &speakers, &row.later))
        return false;
    row.device = device, row.raw = raw != 0, row.alone = alone != 0;
    return speakers == Py_None || roomOf(speakers, row.speakers);
}

PyObject *command(PyObject *self, PyObject *args, PyObject *names)
{
    static const char *known[] = { "number", "kind", "track", "frame", "path", "level", "on", "device", "after", "gain",
                                   "preamp", "join", "seconds", "press", "equalizer", "measured", "night", "voice", "devices", "other", nullptr };
    unsigned long long number = 0, track = 0, after = 0;
    long long frame = 0;
    const char *kind = nullptr, *device = "", *gain = kLevelings[0], *join = kJoins[0];
    PyObject *path = Py_None, *equalizer = Py_None, *record = Py_None, *rows = Py_None, *other = Py_None;
    double level = -1.0; // refused, so that it cannot be forgotten
    int on = 0, press = 0, night = 0, voice = 0;
    Wishes wishes;
    Loudness measured;
    std::vector<uint8_t> line, sung;
    if (!PyArg_ParseTupleAndKeywords(args, names, "Ks|KLOdpsKsdsdpOOppOO:command", const_cast<char **>(known), &number, &kind, &track,
                                     &frame, &path, &level, &on, &device, &after, &gain, &wishes.more, &join,
                                     &wishes.seconds, &press, &equalizer, &record, &night, &voice, &rows, &other))
        return nullptr;
    wishes.night = night != 0;
    wishes.voice = voice != 0;
    static constexpr const char *kKinds[] = { "track", "play", "pause", "seek", "stop", "volume", "mute", "output", "next", "sound", "ring",
                                              "measured", "devices" };
    Command::Kind which {};
    if (!meant(kind, kKinds, "command", which) || !meant(gain, kLevelings, "gain", wishes.leveling)
        || !meant(join, kJoins, "join", wishes.join) || (equalizer != Py_None && !equalizingOf(equalizer, wishes.equalizer))
        || (record != Py_None && !measuredOf(record, measured, line, sung)))
        return nullptr;
    if (press && which != Command::Kind::Play) {
        PyErr_SetString(PyExc_ValueError, "a press is one on Play");
        return nullptr;
    }
    std::shared_ptr<DeviceTable> table;
    if (which == Command::Kind::Devices) {
        table = std::make_shared<DeviceTable>();
        if (!rowOf(other, table->other) || !everyOf(rows == Py_None ? nullptr : rows, [&](PyObject *row) { return rowOf(row, table->rows.emplace_back()); }))
            return nullptr;
    }
    Command order { number, which, track, frame, nullptr, level, on != 0, device, after, wishes, measured, std::move(line), std::move(sung),
                    std::move(table) };
    if (path != Py_None) {
        PyObject *bytes = nullptr; // the name as the system has it, so that every file can be named
        if (!PyUnicode_FSConverter(path, &bytes))
            return nullptr;
        std::string name(PyBytes_AsString(bytes), size_t(PyBytes_Size(bytes)));
        Py_DECREF(bytes);
        order.opener = [file = std::move(name)](const std::atomic<bool> &stop, Reason &reason) { return openFile(file, stop, reason); };
    }
    return with(self, [&order, press](Player &player) -> PyObject * {
        if (press && player.press)
            player.press();
        player.engine.command(std::move(order));
        Py_RETURN_NONE;
    });
}

PyObject *speakersIn(uint32_t there)
{
    std::vector<const char *> names;
    for (size_t i = 0; i < Room::kPlaces; ++i)
        if (there >> i & 1)
            names.push_back(kSpeakers[i]);
    return listOf(names, [](const char *name) { return PyUnicode_FromString(name); });
}

PyObject *state(PyObject *self, PyObject *)
{
    return with(self, [](Player &player) {
        static constexpr const char *kPhases[] = { "empty", "opening", "playing", "paused", "ended" };
        const State now = player.engine.state();
        const Segment here = now.where(now.clock.at(player.output->now()));
        return Py_BuildValue(
            "{s:s,s:K,s:N,s:L,s:N,s:N,s:N,s:N,s:N,s:N,s:N,s:N,s:K,s:N,s:N,s:N,s:N,s:N,s:K,s:K,s:K,s:K,s:K,s:K,s:K,s:K,s:s,s:s,s:(KL),s:{s:N,s:d,s:d},s:{s:N,s:N,s:d},s:s}", "phase",
            kPhases[size_t(now.phase)], "track", static_cast<unsigned long long>(now.track), "format", formatOf(now.format),
            "frames", static_cast<long long>(now.frames), "waiting", flag(now.waiting), "open", flag(now.open), "output",
            formatOf(now.given),
            "device", deviceOf(now), "volume",
            now.output.device.empty() ? Py_NewRef(Py_None) : PyFloat_FromDouble(now.volume), "muted", flag(now.muted),
            "sound", wishesOf(now.wishes), "gain", gainOf(now.gain), "next",
            static_cast<unsigned long long>(now.next), "pure", flag(now.pure), "clock", clockOf(now.clock), "segments",
            listOf(now.segments, segmentOf), "results", listOf(now.results, resultOf), "gaps", listOf(now.gaps, gapOf),
            "stalls", static_cast<unsigned long long>(now.stalls), "stalled", static_cast<unsigned long long>(now.stalled), "late",
            static_cast<unsigned long long>(now.late), "refused", static_cast<unsigned long long>(now.refused), "limited",
            static_cast<unsigned long long>(now.limited), "breaches",
            static_cast<unsigned long long>(now.breaches), "wakes", static_cast<unsigned long long>(now.wakes), "news",
            static_cast<unsigned long long>(now.news), "codec",
            now.format.rate ? codecName(now.codec) : "", "not_played", notPlayed(now.narrow), "at", static_cast<unsigned long long>(here.track),
            static_cast<long long>(here.frame), "equalizer", "on", flag(now.equalized), "highest", now.highest, "pregain",
            now.pregain, "speakers", "on", flag(now.staged), "there", speakersIn(now.there), "quieter", now.quieter,
            "ring", now.ring.c_str());
    });
}

PyObject *event(PyObject *self, PyObject *)
{
    return with(self, [](Player &player) { return PyLong_FromLongLong(static_cast<long long>(player.engine.event())); });
}

PyObject *advance(PyObject *self, PyObject *args)
{
    long long frames = 0;
    if (!PyArg_ParseTuple(args, "L:advance", &frames))
        return nullptr;
    return with(self, [frames](Player &player) -> PyObject * {
        if (!player.memory) {
            PyErr_SetString(PyExc_RuntimeError, "a device has a clock of its own");
            return nullptr;
        }
        MemoryOutput &output = *player.memory;
        std::vector<uint8_t> sound;
        {
            const Unlocked unlocked;
            player.engine.settle();
            for (int64_t left = frames; left > 0;) {
                const auto step = uint32_t(std::min<int64_t>(left, output.running() ? output.period() : 1u << 30));
                output.advance(step);
                player.engine.settle();
                left -= step;
            }
            sound = output.taken();
        }
        return PyBytes_FromStringAndSize(reinterpret_cast<const char *>(sound.data()), Py_ssize_t(sound.size()));
    });
}

PyObject *close(PyObject *self, PyObject *)
{
    std::shared_ptr<Player> player;
    player.swap(reinterpret_cast<EngineObject *>(self)->player);
    {
        const Unlocked unlocked;
        player.reset(); // every thread of it ends here
    }
    Py_RETURN_NONE;
}

// False: Python has the error.
bool consentOf(PyObject *record, Consent &consent)
{
    static const char *const known[] = { "what", "most", "seconds", "alone", nullptr };
    const char *what = nullptr;
    unsigned int seconds = 0;
    int alone = 0;
    if (!entriesOf(record, "a consent", "sdI|p:consent", known, &what, &consent.most, &seconds, &alone))
        return false;
    consent.what = what;
    consent.seconds = seconds;
    consent.alone = alone != 0;
    if (const Reason reason = refusal(consent); reason.failed()) {
        PyErr_SetString(PyExc_ValueError, reason.text.c_str());
        return false;
    }
    return true;
}

PyObject *create(PyTypeObject *type, PyObject *args, PyObject *names)
{
    static const char *known[] = { "rate", "channels", "consent", "listener", "app", "volume", "alone", "name", "icon", "group",
                                   nullptr };
    unsigned int rate = 0, channels = 2;
    PyObject *record = Py_None;
    int listener = 0;
    const char *app = nullptr, *name = nullptr, *icon = "", *group = "";
    int alone = 0;
    double volume = -1.0;
    if (!PyArg_ParseTupleAndKeywords(args, names, "|IIOpzdpzss:Engine", const_cast<char **>(known), &rate, &channels, &record, &listener,
                                     &app, &volume, &alone, &name, &icon, &group))
        return nullptr;
    if (alone && (app || record != Py_None)) {
        PyErr_SetString(PyExc_ValueError, app ? "an app's sounds never have a device for themselves" : "a consent says by itself whether a device may be used alone");
        return nullptr;
    }
    if ((listener && !roadsOf.listener) || (app && !roadsOf.app)) {
        PyErr_SetString(PyExc_ValueError, "this module has no such way to a device");
        return nullptr;
    }
    if ((listener || app) && record != Py_None) {
        PyErr_SetString(PyExc_ValueError, "a consent is for a run that has no other way to a device");
        return nullptr;
    }
    if (app && !(*app && volume >= 0.0 && volume <= 1.0)) {
        PyErr_SetString(PyExc_ValueError, "an app has a name, and its sound a volume from 0 to 1");
        return nullptr;
    }
    Consent consent;
    if (record != Py_None && !consentOf(record, consent))
        return nullptr;
    Format fixed;
    if (rate != 0) {
        fixed = { rate, channels, usualLayout(channels), SampleType::F32, 32, false };
        if (!fixed.usable()) {
            PyErr_SetString(PyExc_ValueError, "no output has this rate or number of channels");
            return nullptr;
        }
    }
    const auto allocate = reinterpret_cast<allocfunc>(PyType_GetSlot(type, Py_tp_alloc));
    PyObject *self = allocate(type, 0);
    if (!self)
        return nullptr;
    auto *player = new (&reinterpret_cast<EngineObject *>(self)->player) std::shared_ptr<Player>();
    try {
        if (record == Py_None && !listener && !app) {
            *player = std::make_shared<Player>(fixed, alone != 0);
        } else if (auto devices = systemDevices({ app ? app : name ? name : Program {}.name, app == nullptr, icon, group })) {
            *player = app        ? std::make_shared<Player>(roadsOf.app(std::move(devices), volume))
                      : listener ? std::make_shared<Player>(roadsOf.listener(std::move(devices), alone != 0))
                                 : std::make_shared<Player>(std::move(devices), std::move(consent));
        } else {
            PyErr_SetString(PyExc_RuntimeError, "this system gives no way to its sound devices");
            Py_CLEAR(self);
        }
    } catch (const std::exception &error) {
        PyErr_SetString(PyExc_RuntimeError, error.what());
        Py_CLEAR(self);
    }
    return self;
}

void destroy(PyObject *self)
{
    PyTypeObject *type = Py_TYPE(self);
    {
        const Unlocked unlocked; // as close() does
        std::destroy_at(&reinterpret_cast<EngineObject *>(self)->player);
    }
    const auto release = reinterpret_cast<freefunc>(PyType_GetSlot(type, Py_tp_free));
    release(self);
    Py_DECREF(type);
}

PyMethodDef methods[] = {
    { "command", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(command)), METH_VARARGS | METH_KEYWORDS,
      "command(number, kind, track=0, frame=0, path=None, level=-1, on=False, device='', after=0, gain='off', preamp=0,\n"
      "join='gapless', seconds=0, press=False, equalizer=None, measured=None, night=False, voice=False, devices=None, other=None):\n"
      "play, pause, stop, or\n"
      "- track (track, path, frame, measured). Without a path: the one with this number that follows already;\n"
      "- next (track, path, after, on, measured): it follows the track after, in place of all that followed that before. on:\n"
      "  the music goes on from one to the other, so nothing but a gapless join will do. Without a path nothing follows.\n"
      "  measured: None or dict(loudness=None, peak=0, mixture=0, album=None, album_peak=0, line=None, voice=None), what Measure.run() has\n"
      "  found out of this song and album_loudness() of its album, None or 0 where nobody knows. It counts where a tag for\n"
      "  the loudness would, if the file has none or one that is more than 6 dB too loud, and the state's gain then has the\n"
      "  source 'measured'. From the line Night Mode is planned;\n"
      "- measured (track, measured): the same, known only now, all of it. If nothing of the song was heard yet, it is as if it\n"
      "  had come with it. Else its gain stays what it is until it is played anew, and only the Visualizers and Night Mode go\n"
      "  over to it;\n"
      "- seek (frame, and track if no other one is meant);\n"
      "- volume (level, 0 to 1, what every number is multiplied by; it grows louder by 20 dB a second at most, whoever asks\n"
      "  for it; device: the one it is meant for. If that is not in use, only its row changes, and nothing of what is heard.\n"
      "  Without it: the one the state shows at that moment, or, as long as nobody has sent a table or named a device here,\n"
      "  every device),\n"
      "  mute (on);\n"
      "- devices (devices, a list of rows, and other, a row for a device in none of them): what holds for each, in place of all\n"
      "  that held before. A row: dict(device=, volume=, raw=False, alone=False, speakers=None, later=0). At most 64; one thing\n"
      "  wrong in it refuses all of it. Only what changes for the device in use is heard: its volume, at once if it is lower\n"
      "  and by 20 dB a second if it is higher, its speakers within 30 ms, and the other two open the device anew. The volume\n"
      "  stands before the first frame on a device. One in no row gets that of other or the one in use, whichever is lower.\n"
      "  raw: the sound goes past the system's effects, as an equalizer or a leveling of the loudness. It stays shared, and\n"
      "  what the device itself does stays. The state's device says in raw whether it does, in effects why it cannot, and in\n"
      "  all for each device, as the third entry, whether it offers that. One that does not plays as ever.\n"
      "  alone: it is ours alone, if the engine was made with that leave. In other it is refused.\n"
      "  later: milliseconds, -500 to 500, by which the sound\n"
      "  reaches the ear later than the device says: the clock goes by them, and no sound does.\n"
      "  speakers: None or dict(kind='', places={}, crossover=0, boosted=False, upmix='off', balance=0, crossfeed=0,\n"
      "  mono=False, swapped=False). The kind is headphones, stereo, 2.1, 4.0, 5.1, 7.1, or\n"
      "  '' for what the device says. places: by a speaker's name (as state() names them) dict(level=0, distance=0,\n"
      "  there=True), in dB and in metres, 0 for one that nobody has measured. What lies below the crossover, in Hz, goes to\n"
      "  the bass speaker, or to the front pair if there is none. boosted: the amplifier makes that channel 10 dB louder.\n"
      "  upmix: off, everywhere or surround. balance: -1, all to the left, to 1. crossfeed: 0 to 1, with two speakers only.\n"
      "  What that takes of the loudness comes back as far as the volume has room for it;\n"
      "- sound (gain: off, track or album; preamp: dB on top of it; join: gapless, fade or crossfade; seconds of a fade;\n"
      "  equalizer: None or dict(sliders=[], bands=[], pregain=None), all of it in dB. 10, 15 or 31 sliders, from low to high.\n"
      "  A band is dict(kind=, frequency=, gain=, width=), a bell, low_shelf or high_shelf, its width in octaves. The gain\n"
      "  before it all is, if it is None, as much less as the curve's highest point is more.\n"
      "  night: inside a song loud places are turned down and quiet ones up, for listening at low volume. It is planned from\n"
      "  the song's line before anything is heard: one level for each section, which moves only where the song itself changes.\n"
      "  A song without a line has one level all the way. It comes and goes within a second;\n"
      "  voice: the leading voice is raised by one amount for the whole song, along the line that was measured of it. The song\n"
      "  is played 1.5 dB softer with it. Off or without a line, neither the lift nor the reduction applies.\n"
      "  All of it holds for this and every later song, and what is left out is as here;\n"
      "- output (device, '' for wherever the system plays);\n"
      "- ring (on): the sound for the Visualizers, in memory that every program of this user can read: every song at -18 LUFS,\n"
      "  if its loudness is known, whatever the listener gets. state()['ring'] has its name, '' for none, and smp.audio.ring\n"
      "  reads it. A stream that needs more of it gets one with another name.\n"
      "The number only rises; the answer comes with the state's results. press: this play is the listener's own press on Play,\n"
      "which opens a listener's engine's way to a device. To every other engine it means nothing." },
    { "state", state, METH_NOARGS,
      "state() -> dict: everything about the engine at this moment. volume: that of the device in use, None without one.\n"
      "Of the device known\n"
      "says whether it has a row of its own, later its correction, which the clock has in it, and naming why the system does not\n"
      "show the engine's name. not_played: what of the track is there and is not played, known\n"
      "as soon as it is open: 'width' where only the places of its sounds are heard and not how wide they are (HE-AAC v2), else ''. It is no fault, and no\n"
      "result tells of it." },
    { "event", event, METH_NOARGS,
      "event() -> int: a Windows event's handle, or a Linux eventfd, set while state() has something new to say and cleared by\n"
      "asking for it. core.audio.news.wait sleeps until then. Only what changes sets it, never a song that simply plays: the\n"
      "place is to be computed from the state's clock and segments. It is for one host, and goes with the engine." },
    { "advance", advance, METH_VARARGS,
      "advance(frames) -> bytes: lets that much time pass and gives the sound played meanwhile, in the output's format." },
    { "close", close, METH_NOARGS,
      "close(): lets what is heard on a device fade, and ends every thread of the engine. Its other methods refuse from\n"
      "then on." },
    { nullptr, nullptr, 0, nullptr }
};

PyType_Slot slots[] = {
    { Py_tp_doc, const_cast<char *>(
        "Engine(rate=0, channels=2, consent=None, listener=False, app=None, volume=-1, alone=False, name=None, icon='',\n"
        "group=''): the player's engine, playing into\n"
        "memory. It opens no device. With a rate the output is like a shared device: 32 bit floats at that rate, for that many\n"
        "channels, whatever a track has. Without one it takes every track as it is.\n\n"
        "With a consent, somebody's agreement to this one run, it plays on the system's devices: dict(what=, most=, seconds=,\n"
        "alone=False), what is to be heard, how loud at most (dB of full scale, -40 or less), for how long, and whether a\n"
        "device may be taken from every other program.\n\n"
        "alone: the leave to have a device for itself where a row says so, which silences every other program. The music's\n"
        "process alone gives it. Without it such a row is refused when it comes to opening.\n\n"
        "name, icon, group: what the system's list of volumes shows for every stream. Windows: the picture is a file and\n"
        "perhaps a comma and its number there, the group a GUID in braces. Linux: a name of the icon theme, and an identity.\n\n"
        "listener: it plays on the system's devices from the listener's first press on Play on (command, press),\n"
        "and every start begins at -40 dB. Only a player's own module does that; every other one refuses.\n\n"
        "app, volume: an app's name, and how loud its sound begins, from 0 to 1: it plays on the system's devices, never alone,\n"
        "when the app wants to. Only the module that the products carry does that; every other one refuses.") },
    { Py_tp_new, reinterpret_cast<void *>(create) },
    { Py_tp_dealloc, reinterpret_cast<void *>(destroy) },
    { Py_tp_methods, methods },
    { 0, nullptr }
};

PyType_Spec spec = { SRPSS_AUDIO_MODULE_NAME ".Engine", int(sizeof(EngineObject)), 0, Py_TPFLAGS_DEFAULT, slots };

} // namespace

bool addEngine(PyObject *module, const Roads &roads)
{
    roadsOf = roads;
    return addType(module, "Engine", spec);
}

} // namespace srpss_audio
