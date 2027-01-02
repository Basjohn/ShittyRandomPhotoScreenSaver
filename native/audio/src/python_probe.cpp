// What a file says of itself, as Python has it. It works on the thread that asks, and Python's lock is free meanwhile.
#include "python_probe.h"

#include <atomic>
#include <cmath>
#include <exception>
#include <memory>
#include <string>

#include "probe.h"
#include "python_values.h"

namespace srpss_audio {

namespace {

struct Question {
    std::string path;
    bool wantsCover = false;
    std::atomic<bool> stop { false };
};

PyObject *textOf(const std::string &text) { return PyUnicode_FromStringAndSize(text.data(), Py_ssize_t(text.size())); }

// None: nobody says it.
PyObject *numberOf(int64_t number, bool isSaid)
{
    if (isSaid)
        return PyLong_FromLongLong(number);
    Py_RETURN_NONE;
}

PyObject *coverOf(const std::optional<Cover> &cover, bool wantsCover)
{
    if (!cover)
        Py_RETURN_NONE;
    static constexpr const char *kKinds[] = { "", "jpeg", "png", "gif", "webp", "bmp" };
    static_assert(std::size(kKinds) == size_t(PictureKind::Bmp) + 1);
    const PictureHead &head = cover->head;
    PyObject *const data = wantsCover ? bytesOf(cover->bytes.data(), cover->bytes.size()) : Py_NewRef(Py_None);
    return Py_BuildValue("{s:s,s:N,s:N,s:K,s:N,s:N}", "kind", kKinds[size_t(head.kind)], "width", numberOf(head.width, head.width > 0),
                         "height", numberOf(head.height, head.height > 0), "size", static_cast<unsigned long long>(cover->size),
                         "front", flag(cover->isFront), "data", data);
}

// How loud its tags say it is, in the numbers that command() takes as `measured`.
PyObject *loudnessOf(const Loudness &said)
{
    const auto units = [](const Loudness::Level &level) -> PyObject * {
        if (level.source != Loudness::Source::None)
            return PyFloat_FromDouble(-18.0 - level.gain);
        Py_RETURN_NONE;
    };
    const Loudness::Source by = said.track.source != Loudness::Source::None ? said.track.source : said.album.source;
    return Py_BuildValue("{s:s,s:N,s:d,s:N,s:d}", "source", sourceName(by), "track", units(said.track), "peak", said.track.peak,
                         "album", units(said.album), "album_peak", said.album.peak);
}

PyObject *idsOf(const SongTexts &say)
{
    return Py_BuildValue("{s:N,s:N,s:N,s:N,s:N,s:N}", "recording", textOf(say.recordingId), "track", textOf(say.releaseTrackId),
                         "release", textOf(say.releaseId), "release_group", textOf(say.releaseGroupId), "artists",
                         listOf(say.artistIds, textOf), "album_artists", listOf(say.albumArtistIds, textOf));
}

PyObject *run(PyObject *self, PyObject *)
{
    Question &question = held<Question>(self);
    std::optional<Probed> found;
    uint64_t taken = 0;
    try {
        const Unlocked unlocked;
        Reason reason;
        if (const std::unique_ptr<Reader> reader = openFile(question.path, question.stop, reason))
            found = probe(*reader, question.wantsCover, question.stop), taken = reader->taken();
        else if (!question.stop.load())
            found.emplace().trouble = std::move(reason);
    } catch (const std::exception &error) {
        PyErr_SetString(PyExc_RuntimeError, error.what());
        return nullptr;
    }
    if (!found)
        Py_RETURN_NONE;
    const Probed &is = *found;
    const SongTexts &say = is.texts;
    return Py_BuildValue("{s:N,s:N,s:N,s:N,s:N,s:N,s:N,s:N,s:N,s:N,s:N,s:N,s:N,s:N,s:N,s:N,s:N,s:N,s:N,s:N,s:N,s:N,s:N,s:N,s:N,s:s,s:N,s:s,s:s,s:s,s:N,s:N,s:N,s:N,s:N,s:N,s:K,s:K,s:i}", "title", textOf(say.title),
                         "artist", textOf(say.artist), "album_artist", textOf(say.albumArtist), "original_date", textOf(say.originalDate),
                         "title_sort", textOf(say.titleSort), "artist_sort", textOf(say.artistSort), "album_sort", textOf(say.albumSort),
                         "album_artist_sort", textOf(say.albumArtistSort), "composer_sort", textOf(say.composerSort),
                         "compilation", PyBool_FromLong(say.isCompilation),
                         "artists", listOf(say.artists, textOf), "album_artists", listOf(say.albumArtists, textOf), "album", textOf(say.album),
                         "track", numberOf(say.track, say.track >= 0), "tracks", numberOf(say.tracks, say.tracks >= 0),
                         "disc", numberOf(say.disc, say.disc >= 0), "discs", numberOf(say.discs, say.discs >= 0),
                         "date", textOf(say.date), "year", numberOf(say.year, say.year >= 0), "genres", listOf(say.genres, textOf),
                         "composers", listOf(say.composers, textOf), "comment", textOf(say.comment), "cover", coverOf(is.cover, question.wantsCover),
                         "frames", numberOf(is.frames, is.frames >= 0), "format", formatOf(is.format),
                         "codec", is.format.rate ? codecName(is.codec) : "", "bit_rate", numberOf(std::llround(is.bitRate()), is.bitRate() > 0),
                         "not_played", notPlayed(is.narrow), "fault", faultName(is.trouble.fault), "reason", is.trouble.text.c_str(),
                         "loudness", loudnessOf(is.loudness), "rating", numberOf(say.rating, say.rating > 0), "moods", listOf(say.moods, textOf),
                         "lyrics", flag(say.hasLyrics), "musicbrainz", idsOf(say), "estimated", flag(is.guessed),
                         "packed", static_cast<unsigned long long>(is.packed), "read", static_cast<unsigned long long>(taken),
                         "read_by", kReadBy);
}

PyObject *stop(PyObject *self, PyObject *)
{
    held<Question>(self).stop.store(true);
    Py_RETURN_NONE;
}

PyObject *create(PyTypeObject *type, PyObject *args, PyObject *names)
{
    static const char *known[] = { "path", "cover", nullptr };
    PyObject *path = nullptr; // the name as the system has it, so that every file can be named
    int wantsCover = 0;
    if (!PyArg_ParseTupleAndKeywords(args, names, "O&|p:Probe", const_cast<char **>(known), PyUnicode_FSConverter, &path, &wantsCover))
        return nullptr;
    PyObject *const self = holderOf<Question>(type, path);
    if (self)
        held<Question>(self).wantsCover = wantsCover != 0;
    Py_DECREF(path);
    return self;
}

PyMethodDef methods[] = {
    { "run", run, METH_NOARGS,
      "run() -> dict or None: opens the file as the player would, on this thread and without Python's lock, and plays nothing\n"
      "of it. None: it was stopped. A text that nobody has written is '', a list [], a number None.\n"
      "- title, album, comment;\n"
      "- artist, album_artist: as they are credited, in one text;\n"
      "- artists, album_artists, genres, composers: lists of the single names: from ARTISTS where a tagger wrote it, else parted\n"
      "  at ';'. A name with a stroke or a comma in it stays whole, unless the credit shows that it is several;\n"
      "- title_sort, artist_sort, album_sort, album_artist_sort, composer_sort: as they stand in a list ('Beatles, The');\n"
      "- original_date: when it came out first; compilation: True or False;\n"
      "- track, tracks, disc, discs: which one it is, of how many;\n"
      "- date: as it is written, a year, a day or more; year: the year in it;\n"
      "- cover: None, or a dict of the best picture there is: kind ('jpeg', 'png', 'gif', 'webp', 'bmp'), width and height (None:\n"
      "  the picture does not say so at its beginning), size in bytes, front (the file calls it the front cover), and data: its\n"
      "  bytes, if they were asked for, else None;\n"
      "- frames, format, codec, not_played: as state() of an engine has them. frames is None where only playing it tells;\n"
      "- estimated: frames is only about how long it is, and the bit rate with it: the file says it nowhere, and nobody has\n"
      "  read it through. An engine and Measure do and have the right number;\n"
      "- packed: bytes that its sound takes. With codec, format and frames it is the outside of the sound: no tag and no other\n"
      "  name changes any of them, not even an estimate;\n"
      "- bit_rate: how many bits a second of its sound takes in the file, all of it together;\n"
      "- loudness: what its tags say of that: dict(source=, track=, peak=, album=, album_peak=), in LUFS, None and 0 where they\n"
      "  say nothing. source: whose word it is, as state() names it;\n"
      "- rating: 1 to 100, 20 for each star; moods: a list; lyrics: whether there are any;\n"
      "- musicbrainz: dict(recording=, track=, release=, release_group=, artists=[], album_artists=[]), their numbers for it;\n"
      "- read: how many bytes of the file that took; read_by: a number to be kept with the others. When runtime_info() has a\n"
      "  higher one the file has more to say than was asked then;\n"
      "- fault and reason: why it cannot be played, with a rate of 0, or not to its end, where a later part of it cannot be\n"
      "  opened. Else both are ''. Its tags may be there all the same. That something is missing inside it shows only when\n"
      "  it is unpacked: Measure tells of that." },
    { "stop", stop, METH_NOARGS, "stop(): run() ends with None at once, or as soon as it begins. For any thread." },
    { nullptr, nullptr, 0, nullptr }
};

PyType_Slot slots[] = {
    { Py_tp_doc, const_cast<char *>(
        "Probe(path, cover=False): what a file says of itself in its tags, and how long and of what kind its sound is. Most\n"
        "files say that at their beginning and at their end, and no more of them is read. No\n"
        "engine and no device is needed. cover: whether the bytes of the picture are wanted, too.") },
    { Py_tp_new, reinterpret_cast<void *>(create) },
    { Py_tp_dealloc, reinterpret_cast<void *>(letGo<Question>) },
    { Py_tp_methods, methods },
    { 0, nullptr }
};

PyType_Spec spec = { SRPSS_AUDIO_MODULE_NAME ".Probe", int(sizeof(Holder<Question>)), 0, Py_TPFLAGS_DEFAULT, slots };

} // namespace

bool addProbe(PyObject *module) { return addType(module, "Probe", spec); }

} // namespace srpss_audio
