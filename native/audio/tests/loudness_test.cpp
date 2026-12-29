// Songs at one loudness: what files say of theirs, what is made of it, and what is then heard.
#include <tuple>

#include "../src/sound/gain.h"
#include "numbers.h"
#include "player.h"
#include "tags.h"

using namespace srpss_audio;
using namespace test;

namespace {

using Source = Loudness::Source;
using Limit = Gain::Limit;

constexpr int64_t kSecond = 48000;

const FileKind &kindOf(std::string_view name)
{
    for (const FileKind &kind : fileKinds())
        if (kind.name == name)
            return kind;
    fail("kinds of files", 0, "there is none called " + std::string(name));
}

Loudness loudnessOf(const Bytes &file)
{
    Reason reason;
    const auto track = openTrack(file, reason);
    if (!track)
        fail("open", 0, reason.text);
    return track->loudness();
}

void checkLevel(const Loudness::Level &level, Source source, double gain, double peak = 0.0)
{
    const Case at("source " + std::to_string(int(level.source)) + ", " + std::to_string(level.gain) + " dB, highest " + std::to_string(level.peak));
    CHECK_SAME(int(level.source), int(source));
    CHECK(std::abs(level.gain - gain) < 1e-3);
    CHECK(std::abs(level.peak - peak) < 1e-3);
}

double times(double decibels) { return std::pow(10.0, decibels / 20.0); }

Sound loud(double seconds, uint64_t seed = 1) { return makeLoud(48000, 2, 16, int64_t(seconds * kSecond), seed); }

Bytes wavWith(const Bytes &tag) { return Writer().bytes(makeWav(loud(0.05))).text("id3 ").le(tag.size(), 4).bytes(tag).data; }

// A song that says how loud it is.
Bytes song(const Sound &sound, double track, double album = 0.0)
{
    return kindOf("WAV").make(sound, { "REPLAYGAIN_TRACK_GAIN=" + std::to_string(track) + " dB", "REPLAYGAIN_TRACK_PEAK=0.75",
                                       "REPLAYGAIN_ALBUM_GAIN=" + std::to_string(album) + " dB", "REPLAYGAIN_ALBUM_PEAK=0.75" });
}

Numbers samples(const Sound &sound)
{
    Numbers all;
    for (const int32_t sample : sound.samples)
        all.push_back(double(sample) / 32768.0);
    return all;
}

} // namespace

TEST(every_format_says_how_loud_it_is_and_sounds_the_same_with_and_without)
{
    const Sound sound = loud(0.1);
    for (const FileKind &kind : fileKinds()) {
        const Case at(kind.name);
        const Bytes plain = kind.make(sound, {});
        const Bytes told = kind.make(sound, { "REPLAYGAIN_TRACK_GAIN=-7.25 dB", "replaygain_track_peak=0.987654", "TITLE=no matter",
                                              "Replaygain_Album_Gain=+1,50 dB", "REPLAYGAIN_ALBUM_PEAK=1.100000" });
        const Loudness loudness = loudnessOf(told);
        checkLevel(loudness.track, Source::ReplayGain, -7.25, 0.987654);
        checkLevel(loudness.album, Source::ReplayGain, 1.5, 1.1);
        CHECK(loudnessOf(plain).track.source == Source::None);
        checkBytes(unpacked(told), unpacked(plain), 1, "with and without the notes");
        for (const char *const wrong : { "REPLAYGAIN_TRACK_GAIN=loud", "REPLAYGAIN_TRACK_GAIN=-100 dB", "REPLAYGAIN_TRACK_GAIN=nan",
                                         "REPLAYGAIN_TRACK_GAIN=1e999 dB", "REPLAYGAIN_TRACK_GAIN=" })
            CHECK(loudnessOf(kind.make(sound, { wrong })).track.source == Source::None);
    }
}

TEST(a_loudness_that_counts_from_elsewhere_is_brought_to_the_same_scale)
{
    const Sound sound = loud(0.05);
    // Opus' own counts from -23 LUFS, and is better than any other.
    const Loudness opus = loudnessOf(kindOf("Opus").make(sound, { "R128_TRACK_GAIN=-512", "REPLAYGAIN_TRACK_GAIN=-9 dB", "R128_ALBUM_GAIN=256" }));
    checkLevel(opus.track, Source::R128, 3.0);
    checkLevel(opus.album, Source::R128, 6.0);
    // A file that says what it counts from.
    const FileKind &flac = kindOf("FLAC");
    checkLevel(loudnessOf(flac.make(sound, { "REPLAYGAIN_REFERENCE_LOUDNESS=83.0 dB", "REPLAYGAIN_TRACK_GAIN=-7 dB" })).track, Source::ReplayGain, -1.0);
    checkLevel(loudnessOf(flac.make(sound, { "REPLAYGAIN_REFERENCE_LOUDNESS=-23.00 LUFS", "REPLAYGAIN_TRACK_GAIN=-7 dB" })).track, Source::ReplayGain, -2.0);
    // Apple's: the louder of two channels, 1000 being the wanted loudness.
    const std::string apple = "iTunNORM= 00000FA0 000007D0 00000000 00000000 00000000 00000000 00004000 00002000 00000000 00000000";
    checkLevel(loudnessOf(kindOf("ALAC").make(sound, { apple })).track, Source::SoundCheck, -6.0206, 0.5);
    const Bytes comment = Writer().le(0, 1).text("eng").text("iTunNORM").le(0, 1).text(halves(apple).second).data;
    checkLevel(loudnessOf(wavWith(id3Tag(3, { { "COMM", comment } }))).track, Source::SoundCheck, -6.0206, 0.5);
    // A broadcaster's header.
    Bytes header = Writer().text("bext").le(602, 4).le(0, 602).data;
    const auto put = [&header](size_t at, int value) { header[8 + at] = uint8_t(value), header[8 + at + 1] = uint8_t(value >> 8); };
    put(346, 2), put(412, -1650), put(416, -120);
    checkLevel(loudnessOf(joined(makeWav(sound), header)).track, Source::Broadcast, -1.5, 0.871);
    put(346, 1); // its first version had no such numbers
    CHECK(loudnessOf(joined(makeWav(sound), header)).track.source == Source::None);
}

TEST(an_id3_note_of_two_values_counts_by_its_first_one)
{
    // The unit of the second one is not the first one's.
    const auto counted = [](const std::string &from) {
        return loudnessOf(wavWith(id3Tag(4, { textFrame("REPLAYGAIN_REFERENCE_LOUDNESS=" + from), textFrame("REPLAYGAIN_TRACK_GAIN=-9 dB") }))).track;
    };
    checkLevel(counted("83.0 dB" + std::string(1, '\0') + "x"), Source::ReplayGain, -3.0);
    checkLevel(counted("83.0" + std::string(1, '\0') + "x dB"), Source::ReplayGain, -9.0);
}

TEST(the_mp3_header_of_lame_counts_when_nothing_better_is_there)
{
    Bytes file = kindOf("MP3").make(loud(0.5), {});
    const std::string name = "LAME";
    const auto lame = std::search(file.begin(), file.end(), name.begin(), name.end());
    CHECK(file.end() - lame > 40);
    const auto put = [&lame](size_t at, const Bytes &bytes) { std::copy(bytes.begin(), bytes.end(), lame + ptrdiff_t(at)); };
    put(11, Writer().be(4194304, 4).be((1 << 13) | (3 << 10) | 0x200 | 64, 2).be((2 << 13) | (3 << 10) | 15, 2).data);
    Loudness loudness = loudnessOf(file);
    checkLevel(loudness.track, Source::Lame, -6.4, 0.5);
    checkLevel(loudness.album, Source::Lame, 1.5);

    // An APE tag before an ID3 tag, and that before the header: whoever changes an MP3's own gain corrects the APE tag.
    const Bytes id3 = id3Tag(4, { textFrame("REPLAYGAIN_TRACK_GAIN=-3 dB") }), ape = apeTag({ "REPLAYGAIN_TRACK_GAIN=-5 dB" });
    checkLevel(loudnessOf(joined(joined(id3, file), ape)).track, Source::ReplayGain, -5.0, 0.5);
    checkLevel(loudnessOf(joined(joined(id3, file), joined(ape, Writer().text("TAG").le(0, 125).data))).track, Source::ReplayGain, -5.0, 0.5);
    checkLevel(loudnessOf(joined(id3, file)).track, Source::ReplayGain, -3.0, 0.5);

    put(4, Writer().text("3.93 ").data); // that one counted from 83 dB, and its highest samples were kept in another way
    loudness = loudnessOf(file);
    checkLevel(loudness.track, Source::Lame, -0.4);
    checkLevel(loudness.album, Source::Lame, 7.5);
}

TEST(id3_tags_of_every_kind_are_understood)
{
    const std::string gain = "REPLAYGAIN_TRACK_GAIN=-7.25 dB", peak = "REPLAYGAIN_TRACK_PEAK=0.5";
    const Id3Frame longer = textFrame("NOTES=" + std::string(300, 'x')); // so long that the two ways to write a size differ
    const auto proves = [](const char *what, const Bytes &tag) {
        const Case at(what);
        checkLevel(loudnessOf(wavWith(tag)).track, Source::ReplayGain, -7.25, 0.5);
        checkBytes(unpacked(wavWith(tag)), loud(0.05).stored(), 4, "the sound");
    };
    const auto wide = [](const std::string &note, bool big) { // in 16 bits, with a mark that says in which order
        const auto [called, text] = halves(note);
        Writer out;
        out.le(1, 1);
        for (const std::string &letters : { called + std::string(1, '\0'), text }) {
            out.le(big ? 0xFFFE : 0xFEFF, 2);
            for (const char c : letters)
                out.le(big ? uint64_t(uint8_t(c)) << 8 : uint8_t(c), 2);
        }
        return Id3Frame { "TXXX", out.data };
    };
    const auto guarded = [](const Bytes &plain) {
        Bytes out;
        for (const uint8_t byte : plain) {
            out.push_back(byte);
            if (byte == 0xFF)
                out.push_back(0);
        }
        return out;
    };
    proves("version 2", id3Tag(2, { textFrame("NOTES=" + std::string(300, 'x'), "TXX"), textFrame(gain, "TXX"), textFrame(peak, "TXX") }));
    proves("version 3", id3Tag(3, { longer, textFrame(gain), textFrame(peak) }));
    proves("version 4", id3Tag(4, { longer, textFrame(gain), textFrame(peak) }));
    proves("version 4 with the sizes of version 3", id3Tag(4, { longer, textFrame(gain), textFrame(peak) }, 0, true));
    proves("wide letters", id3Tag(3, { wide(gain, false), wide(peak, true) }));

    const Bytes plain = id3Tag(3, { longer, wide(gain, false), wide(peak, true) });
    const Bytes inside = guarded(Bytes(plain.begin() + 10, plain.end()));
    proves("version 3 with guards", Writer().text("ID3").le(3, 1).le(0, 1).le(0x80, 1).bytes(safe32(inside.size())).bytes(inside).data);
    Id3Frame one = wide(gain, false), two = wide(peak, true);
    one.body = guarded(one.body), one.flags = 2;
    two.body = joined(safe32(two.body.size()), guarded(two.body)), two.flags = 3; // and with its length once more
    proves("version 4 with guards in its frames", id3Tag(4, { longer, one, two }));

    const Bytes frames = id3Tag(3, { textFrame(gain), textFrame(peak) });
    const Bytes second = joined(Writer().be(6, 4).be(0, 6).data, Bytes(frames.begin() + 10, frames.end()));
    proves("a second head", Writer().text("ID3").le(3, 1).le(0, 1).le(0x40, 1).bytes(safe32(second.size())).bytes(second).data);

    // The frame for a player's volume, one for the song and one for the album: a gain in 512ths of a dB, a highest sample.
    const auto volume = [](const char *name, int gain512, int highest) {
        return Id3Frame { "RVA2", Writer().text(name).le(0, 1).le(2, 1).be(1, 2).le(8, 1).le(9, 1).le(1, 1).be(uint64_t(uint16_t(gain512)), 2)
                                      .le(16, 1).be(uint64_t(highest), 2).data }; // the first channel in it is not the whole
    };
    const Loudness loudness = loudnessOf(wavWith(id3Tag(4, { volume("track", -1536, 0x4000), volume("Album", 1024, 0x6000) })));
    checkLevel(loudness.track, Source::Volume, -3.0, 0.5);
    checkLevel(loudness.album, Source::Volume, 2.0, 0.75);
}

TEST(damaged_tags_never_keep_a_song_from_being_played_as_it_is)
{
    const Sound sound = loud(0.1);
    const Notes notes { "REPLAYGAIN_TRACK_GAIN=-7.25 dB", "REPLAYGAIN_TRACK_PEAK=0.9", "NOTES=" + std::string(200, 'x'),
                        kCover + ("=" + std::string(3000, 'y')), "REPLAYGAIN_ALBUM_GAIN=-6 dB" };
    for (const char *const name : { "WAV", "MP3", "WavPack" }) {
        const FileKind &kind = kindOf(name);
        const Bytes file = kind.make(sound, notes), whole = unpacked(file);
        const size_t from = kind.name == "WAV" ? makeWav(sound).size() + 8 : kind.make(sound, {}).size();
        const Case at(kind.name);
        rounds(from, 4 * effort(), [&](Random &random, int) {
            Bytes broken = file;
            for (int64_t k = 0; k <= random.below(4); ++k)
                broken[from + size_t(random.below(int64_t(file.size() - from)))] = uint8_t(random.next());
            if (random.below(4) == 0)
                broken.resize(from + size_t(random.below(int64_t(file.size() - from))));
            checkBytes(unpacked(broken), whole, 1, "the sound");
            const Loudness loudness = loudnessOf(broken);
            CHECK(std::abs(loudness.track.gain) <= 64.0 && std::abs(loudness.album.gain) <= 64.0);
        });
    }
    for (const FileKind &kind : fileKinds()) {
        const Case at(kind.name);
        const Bytes file = kind.make(sound, notes);
        checkLevel(loudnessOf(file).album, Source::ReplayGain, -6.0); // behind the picture
        survive(file, 6000);
        // Little sound, so that most of the damage falls on what the file says of itself.
        survive(kind.make(makeSound(44100, 1, 16, 1200), { notes.front() }), 2500);
    }
}

TEST(a_highest_sample_takes_back_what_a_raise_adds_and_three_decibels_at_most)
{
    const auto check = [](const Gain &gain, Source source, bool album, double asked, double given, Limit limit) {
        const Case at("asked " + std::to_string(gain.asked) + ", given " + std::to_string(gain.given) + ", limit " + std::to_string(int(gain.limit)));
        CHECK_SAME(int(gain.source), int(source));
        CHECK_SAME(gain.album, album);
        CHECK(std::abs(gain.asked - asked) < 1e-9);
        CHECK(std::abs(gain.given - given) < 1e-3);
        CHECK_SAME(int(gain.limit), int(limit));
    };
    const Loudness::Level quiet { Source::ReplayGain, -6.0, 0.5 }, raised { Source::ReplayGain, 3.0, 0.8 };
    const Loudness both { quiet, raised }, one { quiet, {} }, none { {}, {} };
    check(gainOf(both, Leveling::Off, 0.0, 1.0), Source::None, false, 0.0, 0.0, Limit::None);
    CHECK_SAME(gainOf(both, Leveling::Off, 0.0, 1.0).level, 1.0);
    check(gainOf(both, Leveling::Track, 0.0, 1.0), Source::ReplayGain, false, -6.0, -6.0, Limit::None);
    check(gainOf(both, Leveling::Track, 2.0, 1.0), Source::ReplayGain, false, -4.0, -4.0, Limit::None);
    check(gainOf(both, Leveling::Album, 0.0, 1.0), Source::ReplayGain, true, 3.0, 0.938, Limit::Peak); // to 1 dB below full scale
    check(gainOf(one, Leveling::Album, 0.0, 1.0), Source::ReplayGain, false, -6.0, -6.0, Limit::None);
    check(gainOf({ {}, quiet }, Leveling::Track, 0.0, 1.0), Source::ReplayGain, true, -6.0, -6.0, Limit::None);
    check(gainOf(none, Leveling::Track, 5.0, 1.0), Source::None, false, 0.0, 0.0, Limit::None); // nothing is guessed

    const Loudness::Level unknown { Source::Lame, 4.0, 0.0 }, above { Source::ReplayGain, 0.0, 1.25 };
    check(gainOf({ unknown, {} }, Leveling::Track, 0.0, 1.0), Source::Lame, false, 4.0, 0.0, Limit::Unknown);
    check(gainOf({ unknown, {} }, Leveling::Track, -6.0, 1.0), Source::Lame, false, -2.0, -2.0, Limit::None);
    check(gainOf({ above, {} }, Leveling::Track, 0.0, 1.0), Source::ReplayGain, false, 0.0, -1.938, Limit::Peak);

    // One place that goes higher than that is the limiter's. It does not make the whole song softer.
    const auto high = [](double gain, double peak) { return Loudness { { Source::ReplayGain, gain, peak }, {} }; };
    check(gainOf(high(0.0, 2.0), Leveling::Track, 0.0, 1.0), Source::ReplayGain, false, 0.0, -3.0, Limit::Peak);
    check(gainOf(high(4.0, 2.0), Leveling::Track, 0.0, 1.0), Source::ReplayGain, false, 4.0, -3.0, Limit::Peak);
    check(gainOf(high(-6.0, 3.9), Leveling::Track, 0.0, 1.0), Source::ReplayGain, false, -6.0, -9.0, Limit::Peak);
    check(gainOf(high(-12.0, 3.9), Leveling::Track, 0.0, 1.0), Source::ReplayGain, false, -12.0, -12.0, Limit::None);
    // And a tag that asks for more than any song needs does not get it.
    check(gainOf(high(40.0, 0.005), Leveling::Track, 0.0, 1.0), Source::ReplayGain, false, 40.0, 20.0, Limit::Most);
    check(gainOf(high(15.0, 0.005), Leveling::Track, 9.0, 1.0), Source::ReplayGain, false, 24.0, 20.0, Limit::Most);
    check(gainOf(high(40.0, 0.5), Leveling::Track, 0.0, 1.0), Source::ReplayGain, false, 40.0, 5.021, Limit::Peak);

    // Six channels on two speakers cost 7.7 dB. A song that is to be quieter anyway loses only what it was to lose.
    constexpr double quieter = 2.414213562373095;
    check(gainOf(none, Leveling::Track, 0.0, quieter), Source::None, false, 0.0, -7.656, Limit::Speakers);
    check(gainOf({ { Source::ReplayGain, -8.0, 0.9 }, {} }, Leveling::Track, 0.0, quieter), Source::ReplayGain, false, -8.0, -8.0, Limit::None);
    check(gainOf({ { Source::ReplayGain, -2.0, 1.0 }, {} }, Leveling::Track, 0.0, quieter), Source::ReplayGain, false, -2.0, -7.656, Limit::Speakers);

    // Whoever has measured how high that mixture goes gets back all that has room.
    const Loudness tagged { { Source::ReplayGain, -2.0, 1.0 }, {} }, soft { { Source::Measured, 9.0, 0.4 }, {} };
    check(gainOf(none, Leveling::Track, 0.0, quieter, 0.9), Source::None, false, 0.0, 0.0, Limit::None);
    check(gainOf(none, Leveling::Off, 0.0, quieter, 1.3), Source::None, false, 0.0, -2.279, Limit::Speakers);
    check(gainOf(tagged, Leveling::Track, 0.0, quieter, 0.95), Source::ReplayGain, false, -2.0, -2.0, Limit::None);
    check(gainOf(tagged, Leveling::Track, 0.0, quieter, 2.0), Source::ReplayGain, false, -2.0, -6.021, Limit::Speakers);
    check(gainOf(tagged, Leveling::Track, 0.0, quieter, 3.0), Source::ReplayGain, false, -2.0, -7.656, Limit::Speakers); // as if nobody knew
    check(gainOf(soft, Leveling::Track, 0.0, quieter, 0.5), Source::Measured, false, 9.0, 5.021, Limit::Speakers); // to 1 dB below full scale
    check(gainOf(soft, Leveling::Track, 0.0, 1.0, 5.0), Source::Measured, false, 9.0, 6.959, Limit::Peak); // where nothing is mixed it says nothing

    // Whatever is asked for: the highest sample stays within full scale, or has taken back all that a raise adds and 3 dB.
    Random random(4);
    for (int i = 0; i < 20000; ++i) {
        const double peak = 0.01 + 2.0 * random.unit(), more = 48.0 * random.unit() - 24.0, cost = random.below(2) ? 1.0 : 1.0 + 3.0 * random.unit();
        const Gain gain = gainOf(high(40.0 * random.unit() - 20.0, peak), Leveling::Track, more, cost);
        const double least = times(-3.0) * std::min(times(std::min(gain.asked, 20.0)) * cost, 1.0);
        CHECK(gain.level >= least - 1e-12);
        CHECK(peak * gain.level <= 1.0 + 1e-12 || gain.level <= least + 1e-12);
        CHECK(gain.given <= 20.0 + 1e-9);
        CHECK(gain.given <= gain.asked + 1e-9);
        CHECK((gain.limit == Limit::None) == (gain.given > gain.asked - 1e-9));
        // Whoever knows the mixture gives back as much as has room, and never takes more than whoever does not.
        const Loudness song = high(40.0 * random.unit() - 20.0, peak);
        const Leveling wish = i % 2 ? Leveling::Track : Leveling::Off;
        const double mixture = 2.0 * peak * (0.01 + 0.99 * random.unit());
        const Gain measured = gainOf(song, wish, more, 2.0, mixture), blind = gainOf(song, wish, more, 2.0);
        CHECK(measured.level >= blind.level - 1e-12);
        CHECK(mixture / 2.0 * measured.level <= 1.0 + 1e-12 || measured.level <= blind.level + 1e-12);
    }
}

TEST(a_height_that_no_song_has_makes_none_softer)
{
    // One damaged place that is measured, or a tag that counts in another scale: the song is levelled as if nobody had said
    // how high it goes. What a song may have still counts.
    constexpr double quieter = 2.414213562373095; // six channels on two speakers
    const auto check = [](const Gain &gain, double given, Limit limit) {
        const Case at("given " + std::to_string(gain.given) + ", limit " + std::to_string(int(gain.limit)));
        CHECK(std::abs(gain.given - given) < 1e-3);
        CHECK_SAME(int(gain.limit), int(limit));
    };
    for (const double height : { 2.0, 15.9, 200.0, 32767.0 }) {
        const Case at("a height of " + std::to_string(height));
        const bool counts = height == 2.0;
        const auto told = [height](double gain) {
            return loudnessOf(kindOf("WAV").make(loud(0.05), { "REPLAYGAIN_TRACK_GAIN=" + std::to_string(gain) + " dB",
                                                               "REPLAYGAIN_TRACK_PEAK=" + std::to_string(height) }));
        };
        const auto found = [height](double gain) {
            Loudness is, measured = measuredAs(-18.0 - gain);
            measured.track.peak = height; // as a host hands it on, whatever it is
            is.fill(measured);
            return is;
        };
        for (const Loudness &loudSong : { told(-3.0), found(-3.0) })
            check(gainOf(loudSong, Leveling::Track, 0.0, 1.0), counts ? -6.0 : -3.0, counts ? Limit::Peak : Limit::None);
        for (const Loudness &softSong : { told(5.0), found(5.0) })
            check(gainOf(softSong, Leveling::Track, 0.0, 1.0), counts ? -3.0 : 0.0, counts ? Limit::Peak : Limit::Unknown);
        // The same of its mixture to fewer speakers: nothing of what they cost comes back, and no more is lost than that.
        const Gain mixed = gainOf({}, Leveling::Off, 0.0, quieter, height * quieter);
        check(mixed, -7.656, Limit::Speakers);
    }
}

TEST(what_was_measured_counts_as_a_tag_would_and_below_every_one)
{
    const Loudness::Level own { Source::Measured, -6.0, 0.7 }, album { Source::Measured, -4.0, 0.8 };
    const Loudness measured { own, album, 1.5 };
    const auto filled = [&measured](Loudness said) {
        said.fill(measured);
        return said;
    };
    CHECK(filled({}) == measured);
    const Loudness::Level lame { Source::Lame, -2.0, 0.0 }, tag { Source::ReplayGain, 0.0, 0.9 };
    CHECK(filled({ lame, {} }) == (Loudness { { Source::Lame, -2.0, 0.7 }, { Source::None, 0.0, 0.8 }, 1.5 })); // the peak is a fact
    CHECK(filled({ {}, tag }) == (Loudness { { Source::None, 0.0, 0.7 }, tag, 1.5 }));
    CHECK(filled({ tag, tag }) == (Loudness { tag, tag, 1.5 }));
    // The higher of two highest samples counts, and a tag that is far too loud gives way. One that is too soft does not.
    const Loudness::Level low { Source::Lame, -2.0, 0.3 }, loudTag { Source::R128, 0.1, 0.9 }, softTag { Source::R128, -20.0, 0.9 };
    CHECK(filled({ low, low }) == (Loudness { { Source::Lame, -2.0, 0.7 }, { Source::Lame, -2.0, 0.8 }, 1.5 }));
    CHECK(filled({ loudTag, loudTag }) == (Loudness { { Source::Measured, -6.0, 0.9 }, loudTag, 1.5 }));
    CHECK(filled({ softTag, softTag }) == (Loudness { softTag, softTag, 1.5 }));

    // Played: with the numbers from the beginning, with those of the song that follows, and with some that come before
    // anything was heard.
    const Sound sound = loud(1);
    const Numbers all = samples(sound);
    const auto check = [&all](const Numbers &got, size_t from, double level, size_t skipped = 0) {
        for (size_t i = skipped * 2; i < size_t(kSecond / 2) * 2; ++i)
            CHECK(std::abs(got[from + i] - all[i] * level) < 1e-12);
    };
    Player player(stream(SampleType::F64));
    player.sound({ Leveling::Track, 0.0 });
    player.track(makeWav(sound), 1);
    player.next(makeWav(sound), 2, 1, false, measuredAs(-10));
    player.next(song(sound, -3.0), 3, 2, false, measuredAs(-10));
    player.next(makeWav(sound), 4, 3);
    player.settle();
    player.measured(1, measuredAs(-13));
    player.settle();
    CHECK(player.state().gain.source == Source::Measured && player.state().gain.asked == -5.0);
    player.send(Kind::Play);
    player.measured(4, measuredAs(-14));
    player.measured(77, measuredAs(-14));
    const Numbers got = numbers(player.run(4 * kSecond), SampleType::F64);
    check(got, 0, times(-5));
    check(got, size_t(kSecond) * 2, times(-8));
    check(got, size_t(2 * kSecond) * 2, times(-3), 240); // its own tag, and it comes up to it from the last one's
    check(got, size_t(3 * kSecond) * 2, times(-4));
    const State state = player.state();
    size_t refused = 0;
    for (const Result &result : state.results)
        refused += result.kind == Result::Kind::Refused;
    CHECK_SAME(refused, size_t(1)); // there is no 77
    player.clean();
}

TEST(a_song_in_six_channels_is_as_loud_as_its_measured_mixture_allows)
{
    Sound sound { 48000, 6, 16, std::vector<int32_t>(size_t(kSecond) * 6) };
    const Sound left = makeLoud(48000, 1, 16, kSecond);
    for (size_t i = 0; i < left.samples.size(); ++i)
        sound.samples[i * 6] = left.samples[i];
    for (const auto &[leveling, mixture, layout, level, limit] : { std::tuple { Leveling::Off, 0.9, 0x3u, 1.0, Limit::None },
                                                                   std::tuple { Leveling::Off, 1.25, 0x3u, 0.8, Limit::Speakers },
                                                                   std::tuple { Leveling::Track, 0.9, 0x3u, times(-3), Limit::None },
                                                                   std::tuple { Leveling::Off, 0.9, 0x33u, times(-4.6452), Limit::Speakers } }) { // four speakers: another mixture
        const Case at("mixture " + std::to_string(mixture) + ", speakers " + std::to_string(layout));
        const uint32_t channels = layout == 0x3u ? 2 : 4;
        Player player({ 48000, channels, layout, SampleType::F64, 64, false });
        player.sound({ leveling, 0.0 });
        player.track(makeWav(sound), 1, 0, measuredAs(-15, 0.9, mixture));
        player.send(Kind::Play);
        const Numbers got = numbers(player.run(kSecond), SampleType::F64);
        for (size_t i = 0; i < left.samples.size(); ++i)
            CHECK(std::abs(got[i * channels] - left.samples[i] / 32768.0 * level) < 1e-4);
        CHECK(player.state().gain.limit == limit);
        player.clean();
    }
}

TEST(a_song_is_played_at_the_loudness_that_is_wished_for)
{
    const Sound sound = loud(3);
    const Numbers all = samples(sound);
    Player player(stream(SampleType::F64));
    player.sound({ Leveling::Track, 0.0 });
    player.track(song(sound, -6.0, -2.0), 1);
    player.send(Kind::Play);
    const auto check = [&all](const Numbers &got, int64_t first, double level, int64_t from = 0) {
        for (size_t i = size_t(from) * 2; i < got.size(); ++i)
            if (!(std::abs(got[i] - all[size_t(first) * 2 + i] * level) <= 1e-12))
                fail("the song", 0, "frame " + std::to_string(first + int64_t(i / 2)) + " is " + std::to_string(got[i] / all[size_t(first) * 2 + i])
                         + " of itself and not " + std::to_string(level));
    };
    check(numbers(player.run(kSecond / 2), SampleType::F64), 0, times(-6.0));
    State state = player.state();
    CHECK(state.gain.source == Source::ReplayGain && !state.gain.album && state.gain.limit == Limit::None);
    CHECK(std::abs(state.gain.asked + 6.0) < 1e-9 && std::abs(state.gain.given + 6.0) < 1e-9);
    CHECK(!state.pure);

    // Another wish is heard within a tenth of a second, without a jump, and the song goes on where it is.
    int64_t place = kSecond / 2;
    double last = times(-6.0);
    for (const auto &[wish, level] : { std::pair { Wishes { Leveling::Album, 0.0 }, times(-2.0) }, std::pair { Wishes { Leveling::Album, -10.0 }, times(-12.0) },
                                       std::pair { Wishes {}, 1.0 }, std::pair { Wishes { Leveling::Track, 1.5 }, times(-4.5) } }) {
        const Case at("from " + std::to_string(last) + " to " + std::to_string(level));
        player.sound(wish);
        const Numbers got = numbers(player.run(kSecond / 2), SampleType::F64);
        double before = last;
        for (size_t i = 0; i < size_t(kSecond / 10); ++i) {
            const double was = all[(size_t(place) + i) * 2], is = was != 0.0 ? got[i * 2] / was : before;
            CHECK(std::abs(is - before) <= std::abs(level - last) / 500.0 + 1e-9); // the fade lasts 30 ms
            before = is;
        }
        check(got, place, level, kSecond / 10);
        CHECK_SAME(player.state().pure, level == 1.0);
        place += kSecond / 2;
        last = level;
        CHECK_SAME(player.state().where(place).frame, place);
    }
    CHECK_SAME(player.state().stalls, uint64_t(0));
    player.clean();
}

TEST(the_level_of_one_song_goes_over_into_the_next_ones)
{
    // Neither ever gets more than its own: down in the last 30 ms of the first, up in the first 5 of the second.
    const Sound first = loud(2), second = loud(1, 9);
    struct Way {
        const char *what;
        Leveling leveling;
        double one, two; // of the songs, in dB
    };
    for (const Way &way : { Way { "down", Leveling::Track, -2.0, -9.0 }, Way { "up", Leveling::Track, -9.0, -2.0 },
                            Way { "up to the song as it is", Leveling::Track, -9.0, 0.0 }, Way { "per album", Leveling::Album, -5.0, -5.0 } }) {
        const Case at(way.what);
        const bool album = way.leveling == Leveling::Album;
        Player player(stream(SampleType::F64));
        player.sound({ way.leveling, 0.0 });
        player.track(song(first, album ? -2.0 : way.one, -5.0), 1);
        player.next(song(second, album ? -9.0 : way.two, -5.0), 2, 1);
        player.send(Kind::Play);
        Numbers got = numbers(player.run(2 * kSecond + 100), SampleType::F64);
        CHECK(!player.state().pure);
        const Numbers rest = numbers(player.run(kSecond - 100), SampleType::F64);
        got.insert(got.end(), rest.begin(), rest.end());
        const double one = times(way.one), two = times(way.two);
        Numbers wanted = samples(first);
        for (int64_t i = 0; i < 2 * kSecond; ++i) {
            const int64_t left = 2 * kSecond - i;
            const double level = left >= 1440 || two >= one ? one : two + (one - two) * double(left) / 1440.0;
            wanted[size_t(i) * 2] *= level, wanted[size_t(i) * 2 + 1] *= level;
        }
        for (const double value : samples(second)) {
            const size_t i = wanted.size() / 2 - size_t(2 * kSecond);
            const double part = 0.5 - 0.5 * std::cos(3.14159265358979323846 * double(i) / 240.0);
            wanted.push_back(value * (i >= 240 || one >= two ? two : one + (two - one) * part));
        }
        CHECK_SAME(got.size(), wanted.size());
        for (size_t i = 0; i < got.size(); ++i)
            if (!(std::abs(got[i] - wanted[i]) <= 1e-12))
                fail("the songs", 0, "frame " + std::to_string(i / 2) + " is " + std::to_string(got[i]) + " instead of " + std::to_string(wanted[i]));
        CHECK(std::abs(player.state().gain.given - way.two) < 1e-9);
        CHECK_SAME(player.state().pure, way.two == 0.0);
        player.clean();
    }

    // One in six channels has another number behind its speakers' map, and is as loud: nothing gives way.
    const Sound left = loud(1);
    Sound many { 48000, 6, 16, std::vector<int32_t>(size_t(left.frames()) * 6) };
    for (int64_t i = 0; i < left.frames(); ++i)
        many.samples[size_t(i) * 6] = left.samples[size_t(i) * 2];
    for (const bool before : { true, false }) {
        const Case at(before ? "six channels first" : "two channels first");
        Player player(stream(SampleType::F64));
        player.track(makeWav(before ? many : second), 1, 0, measuredAs(-18, 1.0, 1.0));
        player.next(makeWav(before ? second : many), 2, 1, false, measuredAs(-18, 1.0, 1.0));
        player.send(Kind::Play);
        const Numbers got = numbers(player.run(2 * kSecond), SampleType::F64), one = samples(left), two = samples(second);
        for (size_t i = 0; i < one.size(); i += 2) {
            CHECK(std::abs(got[i + (before ? 0 : one.size())] - one[i]) < 1e-12);
            CHECK(std::abs(got[i + (before ? one.size() : 0)] - two[i]) < 1e-12);
        }
        player.clean();
    }
}

TEST(a_song_in_six_channels_gets_its_level_back_on_two_speakers)
{
    // Only the front left speaker has something to say, so what is heard there is the song at its level.
    Sound sound { 48000, 6, 16, std::vector<int32_t>(size_t(kSecond) * 6) };
    const Sound left = makeLoud(48000, 1, 16, kSecond);
    for (size_t i = 0; i < left.samples.size(); ++i)
        sound.samples[i * 6] = left.samples[i];
    for (const auto &[leveling, gain, level] : { std::tuple { Leveling::Off, -10.0, times(-7.6555) }, std::tuple { Leveling::Track, -10.0, times(-10.0) },
                                                 std::tuple { Leveling::Track, -7.8, times(-7.8) }, std::tuple { Leveling::Track, 3.0, times(-7.6555 + 1.4988) } }) {
        const Case at(std::to_string(gain) + " dB" + (leveling == Leveling::Off ? ", not wanted" : ""));
        Player player(stream(SampleType::F64));
        player.sound({ leveling, 0.0 });
        player.track(song(sound, gain), 1); // its highest sample is at 0.75, and 1 dB below full scale is 1.4988 dB above that
        player.send(Kind::Play);
        const Numbers got = numbers(player.run(kSecond), SampleType::F64);
        for (size_t i = 0; i < left.samples.size(); ++i) {
            CHECK(std::abs(got[i * 2] - left.samples[i] / 32768.0 * level) < 1e-4);
            CHECK_SAME(got[i * 2 + 1], 0.0);
        }
        const Gain told = player.state().gain;
        CHECK(std::abs(told.given - 20.0 * std::log10(level)) < 1e-3);
        CHECK((told.limit == Limit::Speakers) == (leveling == Leveling::Off || gain > 0.0));
        player.clean();
    }
}

TEST(a_song_that_says_nothing_keeps_its_level_and_its_numbers)
{
    const Sound sound = loud(1);
    Player player;
    player.sound({ Leveling::Track, 6.0 });
    player.track(makeWav(sound), 1);
    player.send(Kind::Play);
    checkBytes(player.run(kSecond), sound.stored(), 4, "the song");
    const State state = player.state();
    CHECK(state.pure);
    CHECK(state.gain.source == Source::None && state.gain.given == 0.0);
    CHECK(state.wishes == (Wishes { Leveling::Track, 6.0 }));
    player.clean();
}
