// What is done to the sound for the speakers of a room: nothing unless somebody asks for it, nothing that is not the song's,
// and no trace of what was before when it is changed on the way.
#include <limits>

#include "../src/engine/finish.h"
#include "../src/sound/staging.h"
#include "numbers.h"
#include "player.h"

using namespace srpss_audio;
using namespace test;

namespace {

constexpr int64_t kSecond = 48000, kFade = 1440;
constexpr double kRounded = 2.5e-7; // of two sounds in 32 bit floats
constexpr double kNotANumber = std::numeric_limits<double>::quiet_NaN(), kNoEnd = std::numeric_limits<double>::infinity();
constexpr uint32_t kSeven = 0x63F; // front pair, centre, bass, back pair, sides
enum { FL, FR, C, BASS, BL, BR, SL, SR };

using RoomKind = Room::Kind;
using Upmix = Room::Upmix;

Format of(uint32_t rate, uint32_t channels, uint32_t layout = 0)
{
    return { rate, channels, layout ? layout : usualLayout(channels), SampleType::F32, 32, false };
}

// Which of a room's places one speaker is.
Room::Place &at(Room &room, uint32_t speaker) { return room.places[size_t(std::countr_zero(speaker))]; }

Room with(Upmix upmix, double crossover = 0.0, RoomKind kind = RoomKind::AsTheDeviceSays)
{
    Room room;
    room.kind = kind;
    room.upmix = upmix;
    room.crossover = crossover;
    return room;
}

Wishing wishing(const Room &room)
{
    Wishing wishes;
    wishes.room = room;
    return wishes;
}

// All of a sound through a stage, in pieces of changing size, each frame in its place. It begins at frame `place`.
Numbers through(const Room &room, const Format &format, const Numbers &sound, uint64_t seed = 1, int64_t place = 0, bool own = false)
{
    const auto staging = std::make_shared<const Staging>(room, format);
    Stage stage(staging);
    Random random(seed);
    double remembered[Staging::kRemembered] = {};
    const size_t channels = format.channels;
    Numbers all = sound;
    all.resize(all.size() + size_t(staging->ahead()) * channels);
    const auto frames = int64_t(all.size() / channels);
    const std::vector<uint8_t> owns(size_t(Stage::kMostFed), own);
    for (int64_t done = 0; done < frames;) {
        const int64_t count = std::min(1 + random.below(random.below(2) ? 100 : Stage::kMostFed), frames - done);
        stage.pass(remembered, all.data() + size_t(done) * channels, owns.data(), count, place + done);
        done += count;
    }
    return { all.begin() + ptrdiff_t(staging->ahead() * int64_t(channels)), all.end() };
}

Numbers channel(const Numbers &sound, size_t channels, size_t which)
{
    Numbers one;
    for (size_t i = which; i < sound.size(); i += channels)
        one.push_back(sound[i]);
    return one;
}

// A song in stereo on the front pair of so many channels.
Numbers onFront(const Numbers &left, const Numbers &right, size_t channels)
{
    Numbers all(left.size() * channels);
    for (size_t i = 0; i < left.size(); ++i)
        all[i * channels] = left[i], all[i * channels + 1] = right[i];
    return all;
}

double power(const Numbers &sound, size_t first, size_t last)
{
    double sum = 1e-30;
    for (size_t i = first; i < last; ++i)
        sum += sound[i] * sound[i];
    return sum;
}

double peak(const Numbers &sound)
{
    double most = 0;
    for (const double value : sound)
        most = larger(most, std::abs(value));
    return most;
}

double furthest(const Numbers &one, const Numbers &two, size_t first = 0)
{
    CHECK_SAME(one.size(), two.size());
    double most = 0;
    for (size_t i = first; i < one.size(); ++i)
        most = larger(most, std::abs(one[i] - two[i]));
    return most;
}

// Notes with overtones, one after the other, each beginning sharply and dying away.
Numbers melody(uint32_t rate, double seconds, const std::vector<double> &tones, double each, uint64_t seed, double breath = 0.02)
{
    Random random(seed);
    Numbers all;
    for (int64_t i = 0; i < int64_t(seconds * rate); ++i) {
        const double t = double(i) / rate, since = std::fmod(t, each), tone_ = tones[size_t(t / each) % tones.size()];
        double sum = breath * (2.0 * random.unit() - 1.0);
        for (int k = 1; k < 14 && k * tone_ < 0.45 * rate; ++k)
            sum += std::sin(kTurn * k * tone_ * since + k) / k;
        all.push_back(0.12 * sum * std::min(since / 0.003, 1.0) * std::exp(-2.0 * since) * std::min((each - since) / 0.01, 1.0));
    }
    return all;
}

// A voice in the middle, a guitar left, keys right, beats in the middle and a room around all of them.
struct Band_ {
    Numbers voice, guitar, keys, left, right;
};
Band_ playing(uint32_t rate, double seconds, double loud = 1.0)
{
    Band_ band { melody(rate, seconds, { 220, 247, 262, 196 }, 0.75, 1), melody(rate, seconds, { 165, 196, 330, 247 }, 0.3, 2),
                 melody(rate, seconds, { 523, 659, 392, 440 }, 0.5, 3), {}, {} };
    Random random(4);
    double wet[2] = {};
    for (size_t i = 0; i < band.voice.size(); ++i) {
        const double beat = 0.3 * std::exp(-60.0 * std::fmod(double(i) / rate, 0.5)) * (2.0 * random.unit() - 1.0);
        const double low_ = 0.1 * std::sin(kTurn * 55.0 * double(i) / rate);
        for (double &one : wet)
            one = 0.9 * one + 0.012 * (2.0 * random.unit() - 1.0);
        band.left.push_back(loud * (band.voice[i] + band.guitar[i] + beat + low_ + wet[0]));
        band.right.push_back(loud * (band.voice[i] + band.keys[i] + beat + low_ + wet[1]));
    }
    return band;
}

// Every kind of wish there is, one at a time and all together, and what each is called.
std::vector<std::pair<std::string, Room>> rooms()
{
    std::vector<std::pair<std::string, Room>> all { { "everywhere", with(Upmix::Everywhere) }, { "surround", with(Upmix::Surround) },
        { "bass below 80 Hz", with(Upmix::Off, 80.0) }, { "everywhere, bass below 120 Hz", with(Upmix::Everywhere, 120.0) },
        { "surround, bass below 60 Hz", with(Upmix::Surround, 60.0) },
        { "surround without a bass speaker", with(Upmix::Surround, 100.0, RoomKind::Four) } };
    Room distances = with(Upmix::Surround, 80.0);
    for (size_t i = 0; i < Room::kPlaces; ++i)
        distances.places[i] = { 0.5 * double(i) - 2.0, 1.0 + 0.37 * double(i), true };
    all.push_back({ "everything", distances });
    Room ears = with(Upmix::Off, 0.0, RoomKind::Headphones);
    ears.crossfeed = 0.8;
    all.push_back({ "crossfeed", ears });
    ears.balance = -0.4, ears.swapped = true;
    all.push_back({ "crossfeed, to the left, changed over", ears });
    Room one = with(Upmix::Everywhere);
    one.mono = true;
    all.push_back({ "mono everywhere", one });
    return all;
}

} // namespace

TEST(bass_and_the_rest_add_up_to_the_sound_at_every_rate)
{
    double off = 0, beside = 0, shape = 0;
    for (const uint32_t rate : { 44100u, 48000u, 96000u, 192000u })
        for (const double frequency : { 40.0, 80.0, 200.0 }) {
            const Case at_("below " + shown(frequency, 0) + " Hz at " + std::to_string(rate));
            const size_t n = size_t(65536) * (rate > 50000 ? rate / 48000 : 1);
            // An impulse on one speaker: its highs stay there, its lows go to the bass speaker.
            Numbers sound(n * 8);
            sound[n / 2 * 8 + SL] = 1.0;
            const Room room = with(Upmix::Off, frequency);
            const double quieter = Staging(room, of(rate, 8, kSeven)).quieter();
            const Numbers got = through(room, of(rate, 8, kSeven), sound);
            Numbers together(n), low_(n);
            for (size_t i = 0; i < n; ++i) {
                for (size_t c = 0; c < 8; ++c)
                    together[i] += got[i * 8 + c] * quieter;
                low_[i] = got[i * 8 + BASS] * quieter;
                off = larger(off, std::abs(together[i] - (i == n / 2 ? 1.0 : 0.0)));
                for (const int silent : { FL, FR, C, BL, BR, SR })
                    CHECK_SAME(got[i * 8 + size_t(silent)], 0.0);
            }
            std::vector<std::complex<double>> lows(low_.begin(), low_.end());
            transform(lows);
            for (size_t i = 1; i < n / 2; ++i) {
                const double tone_ = double(i) * rate / double(n), wanted = 1.0 / (1.0 + std::pow(tone_ / frequency, 4.0));
                const std::complex<double> is = lows[i] * (i % 2 ? -1.0 : 1.0); // the impulse lies in the middle
                beside = larger(beside, std::abs(is.imag()));                 // nothing of it comes earlier or later
                shape = larger(shape, std::abs(is.real() - wanted));
            }
        }
    note("the speakers of a crossover together are the sound to " + shown(decibels(off), 0) + " dB; its shape is that of a Linkwitz-Riley of the "
         "fourth order to " + shown(decibels(shape), 0) + " dB, without its turning phase (" + shown(decibels(beside), 0) + " dB)");
    CHECK(off < 1e-14);
    CHECK(shape < 0.003);
    CHECK(beside < 1e-9);
}

TEST(without_a_bass_speaker_the_front_has_the_lows_and_an_amplifier_adds_none)
{
    const Format seven = of(48000, 8, kSeven);
    constexpr size_t n = 32768;
    constexpr double kBoost = 3.16227766016837933; // what an amplifier for films does to its bass channel: 10 dB
    // An impulse on one speaker, and how much of a steady sound and of a high one each speaker has of it then.
    const auto from = [&](const Room &room, size_t which) {
        Numbers sound(n * 8);
        sound[n / 2 * 8 + which] = 1.0;
        return through(room, seven, sound);
    };
    const auto steady = [](const Numbers &sound, size_t which) {
        double sum = 0;
        for (const double value : channel(sound, 8, which))
            sum += value;
        return sum;
    };
    Room without = with(Upmix::Off, 90.0);
    at(without, LowFrequency).there = false;
    const double quieter = Staging(without, seven).quieter();
    double worst = 0;
    for (const int which : { FL, FR, C, BL, BR, SL, SR }) {
        const Case at_("without a bass speaker, on speaker " + std::to_string(which));
        const Numbers got = from(without, size_t(which));
        for (size_t i = 0; i < n; ++i) {
            double all = 0;
            for (size_t c = 0; c < 8; ++c)
                all += got[i * 8 + c];
            worst = larger(worst, std::abs(all * quieter - (i == n / 2 ? 1.0 : 0.0)));
        }
        const bool left = which == FL || which == BL || which == SL, middle = which == C;
        // One impulse, so what the slow rate folds back (100 dB down) is in it.
        CHECK(std::abs(steady(got, FL) * quieter - (middle ? 0.5 : left ? 1.0 : 0.0)) < 1e-4);
        CHECK(std::abs(steady(got, FR) * quieter - (middle ? 0.5 : left ? 0.0 : 1.0)) < 1e-4);
        CHECK(which == FL || which == FR || std::abs(steady(got, size_t(which))) < 1e-4);
        CHECK_SAME(peak(channel(got, 8, BASS)), 0.0);
    }
    CHECK(worst < 1e-14);
    // Plain speakers and an amplifier that is known for it: in the room the lows are as loud as the highs both times.
    Room plain = with(Upmix::Off, 90.0), boosted = plain;
    boosted.boosted = true;
    const double ofPlain = steady(from(plain, BL), BASS) * Staging(plain, seven).quieter();
    const double ofBoosted = steady(from(boosted, BL), BASS) * Staging(boosted, seven).quieter() * kBoost;
    note("a sound's lows reach the ear at " + shown(decibels(ofPlain), 6) + " dB from a plain bass speaker and at " + shown(decibels(ofBoosted), 6)
         + " dB from one whose amplifier adds 10; the stage takes " + shown(decibels(Staging(plain, seven).quieter())) + " and "
         + shown(decibels(Staging(boosted, seven).quieter())) + " dB of the level, " + shown(decibels(quieter)) + " without a bass speaker");
    CHECK(std::abs(ofPlain - 1.0) < 1e-4 && std::abs(ofBoosted - 1.0) < 1e-4);
    // A song's own bass channel is made for such an amplifier and stays as it is.
    CHECK(std::abs(steady(from(boosted, BASS), BASS) * Staging(boosted, seven).quieter() - 1.0) < 1e-12);
}

TEST(folded_down_again_it_is_the_song_and_everywhere_is_the_song_everywhere)
{
    const Band_ band = playing(48000, 2.0);
    double worst = 0;
    for (const uint32_t layout : { 0x33u, 0x3Fu, 0x60Fu, kSeven, 0x7u })
        for (const Upmix upmix : { Upmix::Everywhere, Upmix::Surround }) {
            const auto channels = uint32_t(std::popcount(layout));
            const Case at_("layout " + std::to_string(layout) + (upmix == Upmix::Surround ? ", surround" : ", everywhere"));
            const Format room = of(48000, channels, layout);
            const Staging staging(with(upmix), room);
            const Numbers got = through(with(upmix), room, onFront(band.left, band.right, channels));
            const SpeakerMap folds(room, of(48000, 2));
            Numbers folded(band.left.size() * 2);
            folds.apply(got.data(), folded.data(), int64_t(band.left.size()));
            const size_t pairs = (layout & 0x30 ? 1 : 0) + (layout & 0x600 ? 1 : 0);
            const double level = (upmix == Upmix::Everywhere ? 1.0 + double(pairs) * std::sqrt(0.5) : 1.0) / folds.quieter() / staging.quieter();
            for (size_t i = 0; i < band.left.size(); ++i)
                worst = larger(larger(worst, std::abs(folded[2 * i] / level - band.left[i])), std::abs(folded[2 * i + 1] / level - band.right[i]));
            const Numbers centre = layout & FrontCenter ? channel(got, channels, 2) : Numbers {};
            if (upmix == Upmix::Everywhere) {
                CHECK(staging.quieter() == 1.0 && staging.copies() && staging.nothing() == (pairs == 0));
                for (uint32_t c = 0, left = layout; left; ++c, left &= left - 1) {
                    const uint32_t speaker = left & (~left + 1);
                    const Numbers is = channel(got, channels, c);
                    CHECK(is == (speaker & (FrontLeft | BackLeft | SideLeft) ? band.left : speaker & (FrontRight | BackRight | SideRight) ? band.right
                                                                                             : Numbers(band.left.size())));
                }
            } else if (!centre.empty()) {
                CHECK(power(centre, 0, centre.size()) > 0.1 * power(band.voice, 0, band.voice.size()) / std::pow(staging.quieter(), 2.0));
            }
        }
    note("folded down to stereo the song is there again to " + shown(decibels(worst), 0) + " dB");
    CHECK(worst < 1e-13);
}

TEST(the_shared_part_goes_to_the_centre_and_the_room_to_the_back)
{
    const Band_ band = playing(48000, 6.0);
    const Numbers none(band.voice.size());
    const Format seven = of(48000, 6);
    const double quieter = Staging(with(Upmix::Surround), seven).quieter();
    // What of a sound is heard where, in dB of all of it.
    const auto heard = [&](const Numbers &left, const Numbers &right) {
        const Numbers got = through(with(Upmix::Surround), seven, onFront(left, right, 6));
        Numbers shares;
        double all = 0;
        for (size_t c = 0; c < 6; ++c)
            shares.push_back(power(channel(got, 6, c), 0, left.size())), all += shares.back();
        for (double &share_ : shares)
            share_ = 10.0 * std::log10(share_ / all);
        return shares;
    };
    // What lies above 20 kHz stays in front, so this voice has nothing there.
    const Numbers sung = melody(48000, 6.0, { 220, 247, 262, 196 }, 0.75, 1, 0.0);
    const Numbers voice = heard(sung, sung), guitar = heard(band.guitar, none);
    note("a voice alone in the middle: front " + shown(voice[FL]) + " dB, back " + shown(voice[BL]) + " dB of all of it");
    CHECK(voice[C] > -0.01 && voice[FL] < -40.0 && voice[BL] < -100.0 && voice[BASS] < -250.0);
    CHECK(guitar[FL] > -1e-9 && guitar[C] < -250.0 && guitar[FR] < -250.0 && guitar[BL] < -250.0);
    // Two sounds at once that share nothing: the room.
    Random random(9);
    Numbers one, other;
    for (size_t i = 0; i < band.voice.size(); ++i)
        one.push_back(0.2 * random.unit() - 0.1), other.push_back(0.2 * random.unit() - 0.1);
    const Numbers around = heard(one, other);
    CHECK(around[C] < -9.0 && around[BL] > -11.0 && std::abs(around[BL] - around[BR]) < 0.5);
    // The same with the opposite sign on the other side has no middle at all.
    Numbers against = band.guitar;
    for (double &value : against)
        value = -value;
    const Numbers opposed = heard(band.guitar, against);
    CHECK(opposed[C] < -250.0 && opposed[BL] > -7.0);

    // In a band: what is left of the voice when the same is played without it is taken for the voice.
    const Numbers all = through(with(Upmix::Surround), seven, onFront(band.left, band.right, 6));
    Numbers voiceIn, guitarIn;
    for (size_t c = 0; c < 6; ++c) {
        double withVoice = 0, withGuitar = 0;
        const Numbers is = channel(all, 6, c);
        for (size_t i = 0; i < is.size(); ++i)
            withVoice += is[i] * band.voice[i] * quieter, withGuitar += is[i] * band.guitar[i] * quieter;
        voiceIn.push_back(decibels(std::abs(withVoice) / power(band.voice, 0, is.size())));
        guitarIn.push_back(decibels(std::abs(withGuitar) / power(band.guitar, 0, is.size())));
    }
    note("in a band, the voice against its level in the song: centre " + shown(voiceIn[C]) + " dB, front " + shown(voiceIn[FL]) + ", back " + shown(voiceIn[BL])
         + "; the guitar on the left: front left " + shown(guitarIn[FL]) + ", centre " + shown(guitarIn[C]) + ", front right " + shown(guitarIn[FR])
         + ", back left " + shown(guitarIn[BL]) + ", back right " + shown(guitarIn[BR]) + "; a room without anything in it: centre " + shown(around[C])
         + ", front " + shown(around[FL]) + ", back " + shown(around[BL]) + " of all");
    CHECK(voiceIn[C] > 1.0 && voiceIn[FL] < -9.0 && voiceIn[BL] < -30.0);
    CHECK(guitarIn[FL] > -2.0 && guitarIn[C] < -8.0 && guitarIn[FR] < -14.0 && guitarIn[BR] < -20.0);
}

TEST(nothing_in_a_room_follows_how_loud_the_music_is)
{
    const Band_ band = playing(48000, 1.5);
    const Format seven = of(48000, 8, kSeven);
    const Numbers song = onFront(band.left, band.right, 8);
    for (const auto &[name, room] : rooms()) {
        const Case at_(name);
        const Numbers wanted = through(room, seven, song);
        for (const double times : { 2.0, 1.0 / 1024.0 }) {
            Numbers louder = song;
            for (double &value : louder)
                value *= times;
            const Numbers got = through(room, seven, louder);
            for (size_t i = 0; i < got.size(); ++i)
                CHECK(got[i] == wanted[i] * times);
        }
    }
}

TEST(the_same_numbers_come_out_of_a_room_however_they_are_cut_and_whatever_was_before)
{
    const Format seven = of(48000, 8, kSeven);
    const Band_ band = playing(48000, 1.5), other = playing(48000, 1.5, 0.3);
    const Numbers song = onFront(band.left, band.right, 8);
    std::string told;
    for (const auto &[name, room] : rooms()) {
        const Case at_(name);
        const Numbers whole = through(room, seven, song);
        CHECK(through(room, seven, song, 2) == whole);
        const Staging staging(room, seven);
        CHECK(double(staging.memory()) < Staging::kMostSeconds * 48000.0 && staging.ahead() <= staging.memory());
        // The song from its middle on, behind another one: soon it is as if there had never been another.
        const int64_t cut = 5 * 4096;
        Numbers mixed = onFront(other.right, other.left, 8);
        std::copy(song.begin() + cut * 8, song.end(), mixed.begin() + cut * 8);
        const auto from = size_t(cut + staging.memory() - staging.ahead());
        CHECK(furthest(through(room, seven, mixed), whole, from * 8) < 1e-15);
        told += (told.empty() ? "" : ", ") + name + " " + shown(1000.0 * double(staging.memory()) / 48000.0, 0) + " ms";
    }
    note("so long a room remembers: " + told);
}

TEST(a_nearer_speaker_waits_as_long_as_the_sound_needs_to_the_part_of_a_frame)
{
    double off = 0, level = 0;
    for (const uint32_t rate : { 44100u, 48000u, 96000u, 192000u }) {
        const Case at_(std::to_string(rate));
        Room room;
        at(room, FrontLeft).distance = 3.0;
        at(room, FrontRight).distance = 2.5;
        at(room, BackLeft).distance = 1.234;
        at(room, BackRight).distance = 1.0; // the centre nobody has measured
        const size_t n = 32768;
        Numbers sound(n * 6);
        for (size_t c = 0; c < 6; ++c)
            sound[n / 4 * 6 + c] = 1.0;
        const Numbers got = through(room, of(rate, 6), sound);
        const double distances[] = { 3.0, 2.5, 3.0, 3.0, 1.234, 1.0 };
        for (size_t c = 0; c < 6; ++c) {
            const Numbers is = channel(got, 6, c);
            std::vector<std::complex<double>> spectrum(is.begin(), is.end());
            transform(spectrum);
            for (size_t i = 1; double(i) * rate / double(n) < 20000.0; ++i) {
                const double late = (3.0 - distances[c]) / 343.0 * rate, turn = kTurn * double(i) / double(n);
                const std::complex<double> left = spectrum[i] * std::polar(1.0, turn * (double(n / 4) + late));
                off = larger(off, std::abs(std::arg(left)) / turn / rate);
                level = larger(level, std::abs(decibels(std::abs(left))));
            }
        }
    }
    note("a delay is right within " + shown(off * 1e9, 1) + " ns and changes no level by more than " + shown(level, 5) + " dB, up to 20 kHz");
    CHECK(off < 1e-7);
    CHECK(level < 0.001);
}

TEST(crossfeed_leaves_the_middle_alone_and_brings_a_side_to_the_other_ear)
{
    Room room = with(Upmix::Off, 0.0, RoomKind::Headphones);
    room.crossfeed = 0.75;
    const Format two = of(48000, 2);
    const double quieter = Staging(room, two).quieter();
    const Band_ band = playing(48000, 1.0);
    const Numbers middle = through(room, two, onFront(band.voice, band.voice, 2));
    for (size_t i = 0; i < band.voice.size(); ++i)
        CHECK(middle[2 * i] == band.voice[i] * (1.0 / quieter) && middle[2 * i + 1] == middle[2 * i]); // a mono song keeps its tone to the bit
    const auto ears = [&](double frequency) {
        Numbers beep = tone(frequency, 48000, 48000);
        const Numbers got = through(room, two, onFront(beep, Numbers(beep.size()), 2));
        const double all = power(beep, 24000, 48000);
        return std::pair { 10.0 * std::log10(power(channel(got, 2, 0), 24000, 48000) / all) + decibels(quieter),
                           10.0 * std::log10(power(channel(got, 2, 1), 24000, 48000) / all) + decibels(quieter) };
    };
    const auto low_ = ears(100.0), high_ = ears(8000.0);
    note("crossfeed at 0.75, a sound on one side: the near ear and the other one get " + shown(low_.first) + " and " + shown(low_.second) + " dB at 100 Hz, "
         + shown(high_.first) + " and " + shown(high_.second) + " dB at 8 kHz; it takes " + shown(decibels(quieter)) + " dB of the level");
    CHECK(std::abs(low_.first - low_.second - 4.4) < 0.5);
    CHECK(high_.first > -0.5 && high_.second < -25.0);
}

TEST(sides_are_changed_over_made_alike_and_weighed)
{
    const Band_ band = playing(48000, 0.5);
    const Numbers song = onFront(band.left, band.right, 8);
    const Format seven = of(48000, 8, kSeven);
    Room room;
    room.swapped = true;
    const Staging swapped(room, seven);
    CHECK(swapped.copies() && !swapped.nothing());
    CHECK(through(room, seven, song) == onFront(band.right, band.left, 8));
    room = {};
    room.mono = true;
    const Numbers alike = through(room, seven, song);
    for (size_t i = 0; i < band.left.size(); ++i)
        CHECK(alike[8 * i] == (band.left[i] + band.right[i]) / 2.0 && alike[8 * i + 1] == alike[8 * i]);
    room = {};
    for (const double balance : { -1.0, -0.25, 0.5 }) {
        room.balance = balance;
        const Numbers got = through(room, seven, song);
        for (size_t i = 0; i < band.left.size(); ++i)
            CHECK(got[8 * i] == band.left[i] * std::min(1.0 - balance, 1.0) && got[8 * i + 1] == band.right[i] * std::min(1.0 + balance, 1.0));
    }
    // What is said of a speaker goes with the place it stands at, also where the wires are changed over.
    room = {};
    room.swapped = true;
    at(room, FrontLeft).level = -6.0;
    const Numbers got = through(room, seven, song);
    for (size_t i = 0; i < band.left.size(); ++i)
        CHECK(got[8 * i + 1] == band.left[i] * std::pow(10.0, -0.3) && got[8 * i] == band.right[i]);
}

TEST(a_song_with_speakers_of_its_own_is_not_spread)
{
    Random random(3);
    Numbers sound;
    for (size_t i = 0; i < 20000 * 8; ++i)
        sound.push_back(random.unit() - 0.5);
    const Format seven = of(48000, 8, kSeven);
    CHECK(through(with(Upmix::Everywhere), seven, sound, 1, 0, true) == sound);
    const Numbers got = through(with(Upmix::Surround), seven, sound, 1, 0, true);
    const double quieter = Staging(with(Upmix::Surround), seven).quieter();
    for (size_t i = 0; i < got.size(); ++i)
        CHECK(got[i] == sound[i] / quieter);
}

TEST(what_no_room_can_be_is_refused_in_a_sentence)
{
    Player player(stream(SampleType::F32));
    Room good;
    good.balance = 0.5;
    player.sound(wishing(good));
    player.track(makeWav(makeLoud(48000, 2, 16, 4 * kSecond)), 1);
    player.send(Kind::Play);
    player.run(kSecond / 4);
    const double before = player.state().quieter;
    std::vector<Room> wrong(12);
    at(wrong[0], FrontLeft).level = 24.1;
    at(wrong[1], SideRight).level = kNotANumber;
    at(wrong[2], FrontCenter).distance = -0.1;
    at(wrong[3], FrontCenter).distance = kNoEnd;
    at(wrong[4], FrontRight).there = false;
    wrong[5].crossover = 39.0;
    wrong[6].crossover = kNotANumber;
    wrong[7].crossover = 201.0;
    wrong[8].balance = -1.01;
    wrong[9].balance = kNotANumber;
    wrong[10].crossfeed = 1.01;
    wrong[11].crossfeed = -0.01;
    for (size_t i = 0; i < wrong.size(); ++i) {
        const Case at_("wish " + std::to_string(i));
        player.sound(wishing(wrong[i]));
        player.run(kSecond / 100);
        const State state = player.state();
        CHECK(!state.results.empty() && state.results.back().kind == Result::Kind::Refused);
        CHECK(state.results.back().reason.text.size() > 20 && state.results.back().reason.text.back() == '.');
        CHECK(state.staged && state.quieter == before); // what was, is
    }
    player.clean();
}

// Through the whole player.

namespace {

Bytes stereo(const Band_ &band, uint32_t rate)
{
    std::vector<float> samples;
    for (size_t i = 0; i < band.left.size(); ++i)
        samples.push_back(float(band.left[i])), samples.push_back(float(band.right[i]));
    return floatWav(rate, 2, samples);
}

Numbers heard(Player &player, int64_t frames) { return numbers(player.run(frames), SampleType::F32); }

// The song from its start in one room, on eight speakers.
Numbers played(const Bytes &song, const Wishing &wishes, int64_t frames)
{
    Player player(of(48000, 8, kSeven));
    player.sound(wishes);
    player.track(song, 1);
    player.send(Kind::Play);
    const Numbers got = heard(player, frames);
    CHECK_SAME(player.state().stalls, uint64_t(0));
    CHECK_SAME(player.state().limited, uint64_t(0));
    player.clean();
    return got;
}

double apart(const Numbers &one, const Numbers &two, int64_t first, int64_t last)
{
    CHECK(int64_t(one.size()) >= last * 8 && int64_t(two.size()) >= last * 8 && first < last);
    double most = 0;
    for (size_t i = size_t(first) * 8; i < size_t(last) * 8; ++i)
        most = larger(most, std::abs(one[i] - two[i]));
    return most;
}

// Songs behind one another for eight speakers at 48 kHz, as the mixer has them, but without its fades.
struct Row {
    Bell mixer, control;
    std::vector<Cue> cues;

    explicit Row(const std::vector<Bytes> &songs)
    {
        const Format format = of(48000, 8, kSeven);
        std::shared_ptr<const RateFilter> filter;
        for (const Bytes &song : songs) {
            const auto deck = std::make_shared<Deck>(std::make_shared<Song>(cues.size() + 1, Player::reading(song)), 0, mixer, control);
            while (!deck->ready())
                std::this_thread::yield();
            if (const uint32_t rate = deck->format().rate; rate != format.rate && !filter)
                filter = std::make_shared<const RateFilter>(rate, format.rate);
            cues.push_back({ deck, filter, SpeakerMap(deck->format(), format), 1.0, {} });
        }
    }
};

// The next frames for eight speakers, taken in pieces of any size.
Numbers mixOn(Finish &finish, Random &random, int64_t most)
{
    Numbers all;
    while (int64_t(all.size() / 8) < most && !finish.over()) {
        const int64_t wanted = std::min<int64_t>(most - int64_t(all.size() / 8), 1 + random.below(4000));
        const size_t had = all.size();
        all.resize(had + size_t(wanted) * 8);
        std::vector<uint8_t> depths(size_t(wanted), 0);
        std::vector<float> seen(size_t(wanted) * 8);
        const Finish::Piece piece = finish.mix(all.data() + had, depths.data(), seen.data(), wanted);
        all.resize(had + size_t(piece.frames) * 8);
        if (piece.frames == 0)
            std::this_thread::yield();
    }
    return all;
}

// A song in 5.1: another tone on every speaker.
Bytes surrounded(uint32_t rate, double seconds)
{
    std::vector<float> samples;
    for (int64_t i = 0; i < int64_t(seconds * rate); ++i)
        for (int c = 0; c < 6; ++c)
            samples.push_back(float(0.1 * std::sin(kTurn * (300.0 + 200.0 * c) * double(i) / rate)));
    return floatWav(rate, 6, samples);
}

} // namespace

TEST(a_room_that_asks_for_nothing_changes_nothing)
{
    const Sound sound = makeLoud(48000, 2, 16, 4 * kSecond);
    const Bytes whole = sound.stored();
    for (const RoomKind kind : { RoomKind::AsTheDeviceSays, RoomKind::Headphones, RoomKind::Seven }) {
        Room nothing = with(Upmix::Surround, 80.0, kind); // two speakers have nobody to give anything to
        nothing.upmix = kind == RoomKind::Seven ? Upmix::Everywhere : Upmix::Surround;
        Player player;
        player.sound(wishing(nothing));
        player.track(makeWav(sound), 1);
        player.send(Kind::Play);
        checkBytes(player.run(kSecond), slice(whole, 4, 0, kSecond), 4, "in a room that asks for nothing");
        State state = player.state();
        CHECK(state.pure && !state.staged && state.quieter == 0.0 && state.there == 0x3);
        Room low_ = nothing;
        low_.balance = 0.5;
        player.sound(wishing(low_));
        player.run(kSecond / 2);
        CHECK(!player.state().pure && player.state().staged);
        player.sound(wishing(nothing));
        player.run(kSecond / 2);
        checkBytes(player.run(kSecond), slice(whole, 4, 2 * kSecond, kSecond), 4, "switched off again");
        CHECK(player.state().pure && !player.state().staged);
        player.clean();
    }
    // Everywhere on eight speakers is the file's own numbers, too.
    Player player(of(48000, 8, kSeven));
    player.sound(wishing(with(Upmix::Everywhere)));
    player.track(makeWav(sound), 1);
    player.send(Kind::Play);
    const Numbers got = heard(player, kSecond), own = numbers(whole, SampleType::S16);
    for (size_t i = 0; i < size_t(kSecond); ++i)
        for (const int c : { FL, FR, BL, BR, SL, SR })
            CHECK(got[8 * i + size_t(c)] == own[2 * i + size_t(c % 2)]);
    CHECK(player.state().pure && player.state().staged && player.state().there == kSeven);
    player.clean();
}

TEST(what_a_speaker_would_play_that_is_not_there_is_heard_from_the_others)
{
    const Bytes song = surrounded(48000, 6.0);
    const auto levels = [](const Numbers &sound, int64_t first, size_t which) { // of the six tones in one channel
        Numbers all;
        for (int c = 0; c < 6; ++c) {
            std::complex<double> sum;
            for (int64_t i = first; i < first + kSecond / 2; ++i)
                sum += sound[size_t(i) * 8 + which] * std::polar(1.0, kTurn * (300.0 + 200.0 * c) * double(i) / double(kSecond));
            all.push_back(std::abs(sum) / double(kSecond / 4) / 0.1);
        }
        return all;
    };
    const auto are = [](const Numbers &got, const Numbers &wanted) {
        for (size_t i = 0; i < 6; ++i)
            CHECK(std::abs(got[i] - wanted[i]) < 1e-4);
    };
    Player player(of(48000, 8, kSeven));
    player.track(song, 1);
    player.send(Kind::Play);
    const Numbers all = heard(player, kSecond);
    are(levels(all, 1000, C), { 0, 0, 1, 0, 0, 0 });
    are(levels(all, 1000, SL), { 0, 0, 0, 0, 0, 0 });
    player.sound(wishing(with(Upmix::Off, 0.0, RoomKind::Stereo)));
    const Numbers two = heard(player, kSecond);
    const double half = std::sqrt(0.5), sum = 1.0 + 2.0 * half;
    are(levels(two, kSecond / 4, FL), { 1.0 / sum, 0, half / sum, 0, half / sum, 0 });
    for (const int silent : { C, BASS, BL, BR, SL, SR })
        are(levels(two, kSecond / 4, size_t(silent)), { 0, 0, 0, 0, 0, 0 });
    CHECK_SAME(player.state().there, 0x3u);
    Room missing;
    at(missing, FrontCenter).there = false;
    player.sound(wishing(missing));
    const Numbers rest = heard(player, kSecond);
    are(levels(rest, kSecond / 4, FR), { 0, 1.0 / (1.0 + half), half / (1.0 + half), 0, 0, 0 });
    are(levels(rest, kSecond / 4, C), { 0, 0, 0, 0, 0, 0 });
    are(levels(rest, kSecond / 4, BR), { 0, 0, 0, 0, 0, 1.0 / (1.0 + half) });
    CHECK_SAME(player.output.opened(), 1u);
    CHECK_SAME(player.state().stalls, uint64_t(0));
    player.clean();
    // Which pair is meant where the device has two, and a device that has none.
    CHECK_SAME(speakersOf(with(Upmix::Off, 0.0, RoomKind::Five), of(48000, 8, kSeven)), 0x3Fu);
    CHECK_SAME(speakersOf(with(Upmix::Off, 0.0, RoomKind::Five), of(48000, 6, 0x60F)), 0x60Fu);
    CHECK_SAME(speakersOf(with(Upmix::Off, 0.0, RoomKind::Four), of(48000, 2)), 0x3u);
    CHECK_SAME(speakersOf(with(Upmix::Off, 0.0, RoomKind::StereoAndBass), of(48000, 8, kSeven)), 0xBu);
    CHECK_SAME(speakersOf(with(Upmix::Off, 0.0, RoomKind::Stereo), of(48000, 1)), 0x4u);
    CHECK_SAME(speakersOf({}, of(48000, 12)), 0u);
}

TEST(a_room_that_is_changed_on_the_way_sounds_as_if_it_had_always_been_so)
{
    const Bytes song = stereo(playing(48000, 6.0), 48000);
    Equalizing curve { {}, { { Band::Kind::Bell, 30.0, 12.0, 1.0 } }, {} };
    std::vector<std::pair<std::string, Wishing>> wishes { { "nothing", {} } };
    for (const auto &[name, room] : rooms())
        wishes.push_back({ name, wishing(room) });
    wishes.push_back(wishes[7]);
    wishes.back().first += " and 30 Hz";
    wishes.back().second.equalizer = curve;
    double worst = 0;
    int64_t longest = 0;
    Numbers before = played(song, wishes[0].second, 5 * kSecond);
    for (size_t i = 1; i < wishes.size(); ++i) {
        const Case at_("from " + wishes[i - 1].first + " to " + wishes[i].first);
        const Numbers wanted = played(song, wishes[i].second, 5 * kSecond);
        Player player(of(48000, 8, kSeven));
        player.sound(wishes[i - 1].second);
        player.track(song, 1);
        player.send(Kind::Play);
        Numbers got = heard(player, 3 * kSecond);
        player.sound(wishes[i].second);
        const Numbers rest = heard(player, 2 * kSecond);
        got.insert(got.end(), rest.begin(), rest.end());
        size_t parts = 0;
        while (parts < got.size() && got[parts] == before[parts])
            ++parts;
        const auto begins = int64_t(parts / 8);
        CHECK(begins >= 3 * kSecond && begins < 3 * kSecond + kSecond / 10);
        longest = std::max(longest, begins - 3 * kSecond);
        worst = larger(worst, apart(got, wanted, begins + kFade, 5 * kSecond));
        CHECK_SAME(player.state().stalls, uint64_t(0));
        CHECK_SAME(player.state().limited, uint64_t(0));
        player.clean();
        before = wanted;
    }
    note("behind the fade a changed room is at most " + shown(decibels(worst)) + " dB away from one that was so from the start; it begins "
         + shown(1000.0 * double(longest) / double(kSecond), 0) + " ms after the wish at the latest");
    CHECK(worst < kRounded);
}

TEST(a_room_does_not_begin_anew_at_a_join_or_behind_a_jump)
{
    const Band_ band = playing(48000, 6.0);
    const Bytes song = stereo(band, 48000);
    double worst = 0, elsewhere = 0, together = 0;
    const Row row({ song });
    Finish finish(of(48000, 8, kSeven), kSecond / 2);
    Random random(5);
    for (const auto &[name, room] : rooms()) {
        const Case at_(name);
        const Numbers wanted = played(song, wishing(room), 4 * kSecond);
        const size_t cut = size_t(2 * kSecond + 1234);
        const auto half = [&](size_t first, size_t last) {
            const auto of_ = [&](const Numbers &all) { return Numbers(all.begin() + ptrdiff_t(first), all.begin() + ptrdiff_t(last)); };
            return stereo({ {}, {}, {}, of_(band.left), of_(band.right) }, 48000);
        };
        Player joined_(of(48000, 8, kSeven));
        joined_.sound(wishing(room));
        joined_.track(half(0, cut), 1);
        joined_.next(half(cut, band.left.size()), 2, 1);
        joined_.send(Kind::Play);
        CHECK(heard(joined_, 4 * kSecond) == wanted);
        joined_.clean();
        const auto staging = std::make_shared<const Staging>(room, of(48000, 8, kSeven));
        finish.begin(row.cues, 0, { nullptr, staging });
        const Numbers all = mixOn(finish, random, 3 * kSecond);
        for (const int64_t place : { 160, 3000, 60007 }) {
            const Case jump("to " + std::to_string(place));
            finish.begin(row.cues, place, { nullptr, staging });
            Numbers is = mixOn(finish, random, kSecond), was(all.begin() + place * 8, all.begin() + (place + kSecond) * 8);
            const double off = apart(is, was, 0, kSecond);
            if (room.upmix != Upmix::Surround) {
                worst = larger(worst, off);
                continue;
            }
            // The blocks lie elsewhere behind a jump, so the speakers share the sound a little differently.
            elsewhere = larger(elsewhere, off);
            if (name != "surround")
                continue;
            for (Numbers *sound : { &is, &was })
                for (size_t i = 0; i < sound->size(); i += 8)
                    for (size_t side = 0; side < 2; ++side)
                        (*sound)[i + side] += std::sqrt(0.5) * ((*sound)[i + C] + (*sound)[i + BL + side] + (*sound)[i + SL + side]);
            for (size_t i = 0; i < is.size(); i += 8)
                together = larger(larger(together, std::abs(is[i] - was[i])), std::abs(is[i + 1] - was[i + 1]));
        }
    }
    note("behind a jump the sound of a room is at most " + shown(decibels(worst)) + " dB away from the uninterrupted one; surround "
         + shown(decibels(elsewhere)) + " dB in one speaker, " + shown(decibels(together)) + " dB folded down");
    CHECK(worst < 1e-5); // the slow rate of the crossover lies on another grid there, which it folds by so little
    CHECK(elsewhere < 0.1 && together < 2.0 * kRounded);
}

TEST(a_song_in_stereo_goes_over_into_one_with_its_own_speakers_and_back)
{
    // On one speaker behind the listener: the front pair's song, then the other song's own channel, then the first again.
    const Band_ band = playing(48000, 2.0);
    Player player(of(48000, 8, kSeven));
    player.sound(wishing(with(Upmix::Everywhere)));
    player.track(stereo(band, 48000), 1);
    player.next(surrounded(48000, 2.0), 2, 1);
    player.next(stereo(band, 48000), 3, 2);
    player.send(Kind::Play);
    const Numbers got = heard(player, 6 * kSecond);
    for (int64_t i = 0; i < 2 * kSecond; ++i) {
        CHECK(got[size_t(i) * 8 + BL] == double(float(band.left[size_t(i)])));
        const size_t later = size_t(4 * kSecond + i) * 8;
        if (i > kFade)
            CHECK(got[later + SR] == double(float(band.right[size_t(i)])));
        // In the first 30 ms of the other song its front pair is still a little behind the listener, from its first frame on.
        const size_t own = size_t(2 * kSecond + i) * 8;
        const double still = std::max(1.0 - double(i + 1) / double(kFade), 0.0);
        const double turn = kTurn * double(i) / double(kSecond), front = 0.1 * std::sin(300.0 * turn);
        CHECK(std::abs(got[own + BL] - 0.1 * std::sin(1100.0 * turn) - still * front) < 1e-6);
        CHECK(std::abs(got[own + SL] - still * front) < 1e-6);
    }
    CHECK_SAME(player.output.opened(), 1u);
    player.clean();
}

TEST(a_song_with_speakers_of_its_own_begins_at_the_same_frame_however_it_is_cut)
{
    // At another rate both songs are in the same filter at once, so the reel's pieces reach over the join.
    const Band_ band = playing(44100, 2.0);
    const std::vector<Bytes> songs { stereo(band, 44100), surrounded(44100, 2.0) };
    const Format format = of(48000, 8, kSeven);
    const auto staging = std::make_shared<const Staging>(with(Upmix::Everywhere), format);
    const auto cutBy = [&](uint64_t seed) {
        const Row row(songs);
        Finish finish(format, kSecond / 2);
        finish.begin(row.cues, 0, { nullptr, staging });
        Random random(seed);
        return mixOn(finish, random, 3 * kSecond);
    };
    const Numbers once = cutBy(1);
    for (const uint64_t seed : { 2, 3, 4 })
        CHECK(cutBy(seed) == once);
}

TEST(a_step_back_in_a_room_gives_the_same_numbers_again)
{
    const Bytes song = stereo(playing(48000, 5.0, 4.0), 48000); // so loud that the limiter works, too
    const Row row({ song });
    const Format format = of(48000, 8, kSeven);
    Curve curve;
    CHECK(!curve.draw({ std::vector<double>(10, 3.0), {}, 0.0 }).failed());
    const auto equalizer = std::make_shared<const Equalizer>(curve, 48000);
    constexpr int64_t kAhead = kSecond / 2;
    Finish finish(format, kAhead);
    Random random(3);
    const auto everything = rooms();
    for (const auto &[name, room] : everything) {
        const auto staging = std::make_shared<const Staging>(room, format);
        const Treatment treatment { name == "everything" ? equalizer : nullptr, staging };
        finish.begin(row.cues, 0, treatment);
        const Numbers whole = mixOn(finish, random, 3 * kSecond);
        for (int i = 0; i < 6; ++i) {
            const int64_t reached = 1 + random.below(2 * kSecond), place = std::max<int64_t>(reached - random.below(kAhead), 0);
            const Case at_(name + ", from " + std::to_string(reached) + " back to " + std::to_string(place));
            finish.begin(row.cues, 0, treatment);
            mixOn(finish, random, reached);
            finish.back(place);
            const Numbers got = mixOn(finish, random, kSecond / 4);
            CHECK(std::equal(got.begin(), got.end(), whole.begin() + place * 8));
        }
    }
}

TEST(a_room_looks_no_further_ahead_than_the_reel_can_go_back)
{
    const auto widest = [] {
        Room room = with(Upmix::Surround, 40.0, RoomKind::Seven);
        room.places[0].distance = 12.3;
        return room;
    }();
    double furthest_ = 0.0;
    for (const uint32_t rate : { 8000u, 11025u, 22050u, 32000u, 44100u, 48000u, 88200u, 96000u, 176400u, 192000u, 384000u, 768000u }) {
        const Staging staging(widest, of(rate, 8, kSeven));
        const Limiter limiter(rate, 8);
        furthest_ = std::max(furthest_, 0.5 + double(staging.ahead() + limiter.ahead() + Lift(of(rate, 8, kSeven)).ahead()) / rate); // half a second is mixed
    }
    note("the mixer goes back by " + shown(1000.0 * furthest_, 0) + " ms at most");
    CHECK(furthest_ < 1.0);
    // A song that ended in between is still there after a step back.
    const Row row({ stereo(playing(48000, 3.0), 48000), stereo(playing(48000, 3.0, 0.5), 48000) });
    const Format format = of(48000, 8, kSeven);
    std::vector<Cue> cues = row.cues;
    cues[1].join = { Join::Kind::Crossfade, 0.02 };
    const Treatment treatment { nullptr, std::make_shared<const Staging>(widest, format) };
    Finish finish(format, kSecond / 2);
    Random random(5);
    finish.begin(cues, 0, treatment);
    const Numbers once = mixOn(finish, random, 7 * kSecond);
    for (int i = 0; i < 4; ++i) {
        const int64_t place = 3 * kSecond - 1000 * i - 1100, reached = place + kSecond / 2 - 10;
        const Case at_("back to " + std::to_string(place));
        finish.begin(cues, 0, treatment);
        mixOn(finish, random, reached);
        CHECK(finish.holds() == 2);
        cues[1].join.seconds += 1e-9; // nothing that is heard, but the reel has to go back, too
        CHECK(finish.change(cues, treatment));
        finish.back(place);
        const Numbers got = mixOn(finish, random, kSecond);
        CHECK(std::equal(got.begin(), got.end(), once.begin() + place * 8));
    }
}

TEST(what_is_still_on_its_way_to_a_speaker_when_the_last_song_ends_fades)
{
    // A tone to the last frame, and a speaker that is 20 ms nearer than the others.
    std::vector<float> samples;
    for (int64_t i = 0; i < kSecond; ++i)
        samples.insert(samples.end(), 2, float(0.5 * std::sin(kTurn * 200.0 * double(i) / double(kSecond))));
    Room room;
    at(room, FrontLeft).distance = 8.0;
    at(room, FrontRight).distance = 1.0;
    const Numbers got = played(floatWav(48000, 2, samples), wishing(room), kSecond + kSecond / 4);
    double step = 0;
    for (int64_t i = kSecond / 2; i < kSecond + 1000; ++i)
        step = larger(step, std::abs(got[size_t(i) * 8 + FR] - got[size_t(i - 1) * 8 + FR]));
    CHECK(step < 0.5 * kTurn * 200.0 / double(kSecond) * 1.3);
    CHECK_SAME(got[size_t(kSecond) * 8 + FR], 0.0);
}

TEST(no_room_makes_a_song_in_stereo_too_loud)
{
    // As loud as a song can be that is within full scale between its samples too, and pressed until it is nearly a square wave.
    Band_ band = playing(48000, 5.0);
    const double most = std::max(peak(band.left), peak(band.right));
    std::string told;
    for (const double pressed : { 1.5, 4.0 }) {
        Band_ loud = band;
        for (Numbers *side : { &loud.left, &loud.right })
            for (double &value : *side)
                value = std::tanh(2.0 * pressed * value / most) / std::tanh(2.0 * pressed);
        TruePeak height;
        height.begin(48000, 1);
        double between = 1.0;
        for (const Numbers *side : { &loud.left, &loud.right })
            for (size_t i = 0; i + 4096 <= side->size(); i += 4096) {
                height.feed(side->data() + i, 4096);
                between = larger(between, height.highest() * 1.000001); // it counts in 32 bits
            }
        for (Numbers *side : { &loud.left, &loud.right })
            for (double &value : *side)
                value /= between;
        const Bytes song = stereo(loud, 48000);
        double worst = 0;
        std::string where;
        for (const auto &[name, room] : rooms()) {
            const Case at_(name + ", pressed " + shown(pressed));
            Player player(of(48000, 8, kSeven));
            player.sound(wishing(room));
            player.track(song, 1);
            player.send(Kind::Play);
            const double highest = peak(heard(player, 4 * kSecond));
            CHECK_SAME(player.state().limited, uint64_t(0));
            CHECK(std::abs(player.state().quieter - decibels(Staging(room, of(48000, 8, kSeven)).quieter())) < 1e-9);
            if (highest > worst)
                worst = highest, where = name;
            if (pressed < 2.0)
                told += name + " takes " + shown(player.state().quieter) + " dB and leaves " + shown(-decibels(highest)) + ", ";
            player.clean();
        }
        told += "pressed " + shown(pressed) + " times: at most " + shown(decibels(worst)) + " dB of full scale (" + where + "); ";
    }
    note(told);
}

TEST(a_wish_for_speakers_changes_the_room_and_not_the_loudness)
{
    // Crossfeed changes nothing in a song whose sides are alike, but for the room it needs. So beside a player without any
    // wish there is nothing to be heard of it, however often the wish and the volume change, and in no frame.
    std::vector<float> samples;
    for (const double value : playing(48000, 8.0).voice)
        samples.insert(samples.end(), 2, float(value));
    const Bytes song = floatWav(48000, 2, samples);
    Player with_(stream(SampleType::F64)), without(stream(SampleType::F64));
    for (Player *one : { &with_, &without }) {
        one->volume(0.4);
        one->track(song, 1);
        one->send(Kind::Play);
    }
    Random random(8);
    double worst = 0, most = 0, highest = 0;
    for (int step = 0; step < 300; ++step) {
        const Case at_("step " + std::to_string(step));
        if (random.below(3) == 0) {
            const double level = 0.05 + 0.5 * random.unit();
            with_.volume(level);
            without.volume(level);
        }
        if (random.below(2) == 0) {
            Room ears = with(Upmix::Off, 0.0, RoomKind::Headphones);
            ears.crossfeed = 0.25 * double(random.below(5));
            with_.sound(wishing(ears));
        }
        const int64_t frames = 1 + random.below(kSecond / 25);
        const Numbers got = numbers(with_.run(frames), SampleType::F64), wanted = numbers(without.run(frames), SampleType::F64);
        worst = larger(worst, furthest(got, wanted));
        highest = larger(highest, peak(got));
        most = std::max(most, with_.state().quieter);
    }
    note("wishes that take up to " + shown(most) + " dB come and go every few hundredths of a second: at most "
         + shown(decibels(worst)) + " dB away from no wish at all");
    CHECK(worst < kRounded && highest > 0.05 && most > 3.0);
    CHECK_SAME(with_.state().stalls + with_.state().limited, uint64_t(0));
    with_.clean();
    without.clean();
}

TEST(what_a_wish_took_comes_back_as_far_as_the_volume_has_room_and_never_beyond_full_scale)
{
    // Louder than any song, so that the limiter is at work, too.
    const Bytes song = stereo(playing(48000, 5.0, 4.0), 48000);
    auto wishes = rooms();
    Room louder = with(Upmix::Everywhere);
    at(louder, SideLeft).level = 12.0;
    wishes.push_back({ "one of them 12 dB louder", louder });
    double highest = 0;
    uint64_t limited = 0;
    for (const auto &[name, room] : wishes) {
        const Case at_(name);
        Player full(of(48000, 8, kSeven)), player(of(48000, 8, kSeven));
        for (Player *one : { &full, &player }) {
            one->sound(wishing(room));
            one->track(song, 1);
            one->send(Kind::Play);
        }
        const double quieter = Staging(room, of(48000, 8, kSeven)).quieter();
        for (int step = 20; step >= 0; --step) {
            const double level = double(step) / 20.0, wanted = std::min(level * quieter, 1.0);
            const Case volume(shown(level, 2));
            player.volume(level);
            const Numbers got = heard(player, kSecond / 5), was = heard(full, kSecond / 5);
            highest = larger(highest, peak(got));
            for (size_t i = 0; i < got.size(); ++i) {
                CHECK(std::abs(got[i]) <= std::abs(was[i])); // the take is within full scale
                CHECK(i < got.size() / 2 || std::abs(got[i] - was[i] * wanted) < kRounded);
            }
        }
        limited += player.state().limited;
        player.clean();
    }
    CHECK(highest > 0.97 && highest <= 1.0 && limited > 0);
}

TEST(nobody_hears_where_the_volume_has_no_more_to_give_back)
{
    // A dragged volume passes the place where the loudness stops rising. What is then to be heard beside a tone is what that adds.
    std::vector<float> samples;
    for (const double value : tone(1000.0, 48000, 3 * kSecond))
        samples.insert(samples.end(), 2, float(0.5 * value));
    Room ears = with(Upmix::Off, 0.0, RoomKind::Headphones);
    ears.crossfeed = 1.0;
    Player player(stream(SampleType::F64));
    player.sound(wishing(ears));
    player.track(floatWav(48000, 2, samples), 1);
    player.send(Kind::Play);
    Numbers got = numbers(player.run(12000), SampleType::F64);
    for (int step = 1; step <= 72; ++step) {
        player.volume(std::max(1.0 - 0.95 * step / 60.0, 0.05));
        const Numbers more = numbers(player.run(800), SampleType::F64);
        got.insert(got.end(), more.begin(), more.end());
    }
    const double figure = addedToTone(channel(got, 2, 0), 0, 1000.0, 48000, 500.0);
    note("a volume that is dragged past that place adds " + shown(figure) + " dB to a tone, farther than 500 Hz beside it");
    CHECK(figure < -100.0);
    player.clean();
}

TEST(silent_channels_cost_an_equalizer_nothing_and_change_no_number)
{
    Curve curve;
    std::vector<double> sliders;
    for (int i = 0; i < 31; ++i)
        sliders.push_back(i % 3 * 4.0 - 4.0);
    CHECK(!curve.draw({ sliders, {}, {} }).failed());
    const Equalizer equalizer(curve, 192000);
    Random random(6);
    Numbers two, eight;
    for (int64_t i = 0; i < 40 * 4096; ++i)
        for (size_t c = 0; c < 8; ++c) {
            const bool silent = c > 1 && !(c == 5 && i > 30000 && i < 31000); // one channel is heard for a moment
            const double value = silent ? 0.0 : random.unit() - 0.5;
            eight.push_back(value);
            if (c < 2)
                two.push_back(value);
        }
    const auto all = [&](Numbers sound, size_t channels) {
        Numbers memory(equalizer.remembers(uint32_t(channels)), 0.0);
        for (size_t done = 0; done < sound.size(); done += 4096 * channels)
            equalizer.pass(memory.data(), sound.data() + done, 4096, uint32_t(channels));
        return sound;
    };
    const Numbers got = all(eight, 8), wanted = all(two, 2);
    CHECK(channel(got, 8, 0) == channel(wanted, 2, 0) && channel(got, 8, 1) == channel(wanted, 2, 1));
    Numbers alone = channel(eight, 8, 5);
    CHECK(channel(got, 8, 5) == all(alone, 1));
    CHECK(power(channel(got, 8, 5), 31300, 32000) > 1e-6); // behind its sound it rings on
    const bool counts = effort() < 100; // a checked build is no measure
    const double seconds = counts ? 1.0 : 0.05;
    const auto cost = [&](const Numbers &sound, size_t channels) { // its first piece over and over
        Numbers memory(equalizer.remembers(uint32_t(channels)), 0.0), piece(4096 * channels);
        return share(seconds, [&] {
            for (int64_t done = 0; done < int64_t(seconds * 192000); done += 4096) {
                std::copy_n(sound.begin(), piece.size(), piece.begin());
                equalizer.pass(memory.data(), piece.data(), 4096, uint32_t(channels));
            }
        });
    };
    const double ofTwo = cost(two, 2), ofEight = cost(eight, 8);
    note("31 sliders at 192 kHz, of one core: " + shown(ofTwo, 2) + " % for a song in stereo, " + shown(ofEight, 2) + " % on eight speakers");
    CHECK(!counts || ofEight < 1.6 * ofTwo);
}

TEST(a_room_takes_a_small_part_of_one_core)
{
    const bool counts = effort() < 100;
    const double seconds = counts ? 1.0 : 0.05;
    const Band_ band = playing(192000, 0.25);
    std::string told;
    double heaviest = 0;
    for (const uint32_t rate : { 48000u, 192000u })
        for (const auto &[name, room] : rooms()) {
            const Format format = of(rate, 8, kSeven);
            const auto staging = std::make_shared<const Staging>(room, format);
            Stage stage(staging);
            double remembered[Staging::kRemembered] = {};
            const Numbers song = onFront(band.left, band.right, 8);
            const std::vector<uint8_t> own(size_t(Stage::kMostFed), 0);
            Numbers piece;
            int64_t place = 0;
            const double part = share(seconds, [&] {
                for (int64_t done = 0; done < int64_t(seconds * rate); done += Stage::kMostFed, place += Stage::kMostFed) {
                    const auto from = song.begin() + (done % (40000 / Stage::kMostFed * Stage::kMostFed)) * 8;
                    piece.assign(from, from + Stage::kMostFed * 8);
                    stage.pass(remembered, piece.data(), own.data(), Stage::kMostFed, place);
                }
            });
            CHECK(std::isfinite(piece[0]));
            told += (told.empty() ? "" : ", ") + (name == "everywhere" ? std::to_string(rate / 1000) + " kHz: " : "") + name + " " + shown(part, 2) + " %";
            heaviest = std::max(heaviest, part);
        }
    note("a room of eight speakers, of one core: " + told);
    CHECK(!counts || heaviest < 6.0);
}
