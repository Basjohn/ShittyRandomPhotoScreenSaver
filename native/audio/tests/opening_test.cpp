// What a song costs of its file before its first sound, for every kind of file there is.
#include "support.h"
#include "tags.h"

using namespace srpss_audio;
using namespace test;

namespace {

struct Played {
    size_t opened = 0, all = 0; // bytes that were read before the first sound, and up to the end
    Bytes sound;
};

Played played(const Bytes &file, const std::string &name)
{
    size_t count = 0;
    Reason reason;
    const auto track = Track::open(std::make_unique<CountedReader>(file, count), reason);
    CHECK(track != nullptr);
    Played is { count, 0, {} };
    is.sound = readOn(*track);
    is.all = count;
    // Files and sounds by a number, so that two builds can be laid side by side.
    const auto numberOf = [](const Bytes &bytes) { return std::to_string(seedOf({ bytes.begin(), bytes.end() })); };
    note(name + ": " + std::to_string(file.size()) + " bytes (" + numberOf(file) + "), " + std::to_string(is.opened) + " read to open it, "
         + std::to_string(is.all) + " to play it, " + std::to_string(is.sound.size()) + " bytes of sound (" + numberOf(is.sound) + ")");
    return is;
}

} // namespace

TEST(opening_a_song_reads_nothing_of_its_cover)
{
    const Sound sound = makeSound(48000, 2, 16, 96000);
    for (const FileKind &kind : fileKinds()) {
        const Case at(kind.name);
        std::vector<std::string> notes { "TITLE=x", "REPLAYGAIN_TRACK_GAIN=-3 dB", "COMMENT=" + std::string(20000, 'x') };
        const Played plain = played(kind.make(sound, {}), kind.name), told = played(kind.make(sound, notes), kind.name + " with notes");
        checkBytes(told.sound, plain.sound, 1, "with and without notes");
        const Played longer = played(kind.make(sound, { "COMMENT=" + std::string(900000, 'x') }), kind.name + " with a long note");
        const size_t pages = kind.name == "Opus" || kind.name == "Vorbis" ? 4 * 65536 : 0; // Ogg's are read whole, for their checksums
        CHECK(longer.opened <= plain.opened + pages + 5 * 32768); // looks at what stands beside it
        notes.push_back(kCover + ("=" + std::string(900000, 'y')));
        const Played shown = played(kind.make(sound, notes), kind.name + " with a cover");
        checkBytes(shown.sound, plain.sound, 1, "with and without a cover");
        CHECK(shown.opened <= told.opened + pages + 5 * 32768);
    }
}
