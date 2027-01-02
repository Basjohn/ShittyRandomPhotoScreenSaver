// AAC, against the formulas (aac_song.h). Real encoders' files are judged by FFmpeg (judge.py).
#include "aac_song.h"
#include "looked.h"

using namespace srpss_audio;
using namespace test;

namespace {

// Nobody here can write AAC for a given sound: this one is drawn, and as long as the sound. It stays within full scale, so
// that a player has nothing to do about it.
const AddFileKind aacFiles({ "AAC", [](const Sound &sound, const std::vector<std::string> &notes) {
    const Song song = makeSong(sound.rate, kArrangements[sound.channels - 1], uint32_t(sound.frames() / 1024) + 3, uint64_t(sound.frames()),
                               { .level = 1e3 });
    CHECK(std::all_of(song.sound.begin(), song.sound.end(), [](double value) { return std::abs(value) <= 1.0; }));
    return song.mp4({ .tablesFirst = true, .skipped = 1024, .kept = sound.frames(), .clock = sound.rate, .notes = notes });
}, false });

// Opens a file, checks its format and gives its whole sound.
Bytes whole(const Bytes &file, const Song &song)
{
    Reason reason;
    const auto track = openTrack(file, reason);
    if (!track)
        fail("open", 0, reason.text);
    CHECK_SAME(track->format().rate, song.rate);
    CHECK_SAME(track->format().layout, song.layout);
    CHECK_SAME(size_t(track->format().channels), song.channels);
    CHECK(track->format().type == SampleType::F32);
    const Bytes got = readOn(*track);
    CHECK(!track->ending().failed());
    if (!track->gaps().empty())
        fail("a whole song", 0, "has a gap at " + std::to_string(track->gaps()[0].frame));
    CHECK_SAME(int64_t(got.size() / track->format().frameBytes()), track->frames());
    return got;
}

double furthest = 0; // from the formulas, of all songs

void prove(const Bytes &file, const Song &song, int64_t first = 0, int64_t frames = -1)
{
    const Bytes got = whole(file, song);
    const size_t begin = size_t(first) * song.channels;
    const size_t count = frames < 0 ? song.sound.size() - begin : size_t(frames) * song.channels;
    CHECK_SAME(got.size() / 4, count);
    double loudest = 0;
    for (size_t i = 0; i < count; ++i) {
        const double is = valueAt(got, SampleType::F32, i), must = song.sound[begin + i], away = std::abs(is - must);
        loudest = std::max(loudest, std::abs(must));
        furthest = std::max(furthest, away);
        if (!(away <= 1e-7 * std::max(std::abs(must), 1.0))) // a 32 bit float is no finer
            fail("aac", 0, "sample " + std::to_string(i / song.channels) + " of channel " + std::to_string(i % song.channels) + " is "
                     + std::to_string(is) + " instead of " + std::to_string(must));
    }
    CHECK(loudest > 0.01);
}

void refused(const Bytes &file, Fault fault)
{
    Reason reason;
    CHECK(openTrack(file, reason) == nullptr);
    CHECK_SAME(faultName(reason.fault), std::string(faultName(fault)));
    CHECK(!reason.text.empty());
}

// The bits of a program element behind its kind: how many elements are in front, at the sides and behind, and which.
Bytes program(const std::vector<std::vector<Part>> &rows, const std::vector<uint32_t> &subwoofers)
{
    BitWriter out;
    out.put(0, 4), out.put(1, 2), out.put(4, 4);
    for (const auto &row : rows)
        out.put(row.size(), 4);
    out.put(subwoofers.size(), 2), out.put(1, 3), out.put(0, 4);
    out.put(1, 1), out.put(3, 4), out.put(0, 1), out.put(1, 1), out.put(5, 3); // how to mix it down to one or two speakers
    for (const auto &row : rows)
        for (const Part &part : row)
            out.put(part.kind == 1, 1), out.put(part.tag, 4);
    for (const uint32_t tag : subwoofers)
        out.put(tag, 4);
    out.put(9, 4);
    Bytes each;
    for (size_t i = 0; i < out.count(); ++i)
        each.push_back((out.bytes[i / 8] >> (7 - i % 8)) & 1);
    return each;
}

} // namespace

TEST(aac_every_tool_gives_what_the_formulas_give)
{
    for (int round = 0; round < 36; ++round) {
        const Arrangement &arrangement = kArrangements[size_t(round) % kArrangements.size()];
        const uint32_t rate = round % 14 == 13 ? 44000 : kAacRates[round % 14].rate; // the last is no usual one
        const Case at("round " + std::to_string(round) + ": " + std::to_string(rate) + " Hz, arrangement " + std::to_string(arrangement.number));
        const Song song = makeSong(rate, arrangement, 8, uint64_t(round) + 1);
        prove(song.mp4({ .tablesFirst = round % 2 == 0, .quickTime = round % 3 == 0 }), song);
    }
    note("furthest from the formulas: " + std::to_string(furthest * 16777216) + " steps of 24 bit sound");
}

// The formulas are met to within a rounding of 32 bits. This notices much less: every sample of a few songs is counted in millionths of
// full scale, so a change far below one of them moves some of the many over a border, while what two systems' sines differ by, a
// billionth of that, moves none. Whoever changes AAC-LC's sound on purpose writes the new sums here, and says why in the commit.
TEST(aac_its_sound_is_what_it_was)
{
    const auto sum = [](const Bytes &data) { return seedOf(std::string(data.begin(), data.end())); };
    struct Known {
        size_t arrangement;
        bool noise;
        uint64_t file, sound;
    };
    static constexpr Known kKnown[] = {
        { 0, false, 3983386257498820334u, 5440456754794686779u },
        { 1, false, 8412149280968057063u, 9274305217770720874u },
        { 1, true, 4603140211805309048u, 13699569428406710465u },
        { 5, false, 6285372501349646841u, 17391943922146780031u },
    };
    for (const Known &known : kKnown) {
        const Case what("song " + std::to_string(&known - kKnown));
        const Bytes file = makeSong(44100, kArrangements[known.arrangement], 24, 900 + known.arrangement, { .noise = known.noise, .level = 1e4 }).mp4();
        Reason reason;
        const auto track = openTrack(file, reason);
        CHECK(track != nullptr);
        const Bytes sound = readOn(*track);
        Writer counted;
        for (size_t i = 0; i < sound.size() / 4; ++i)
            counted.be(uint64_t(int64_t(std::floor(valueAt(sound, SampleType::F32, i) * 0x1p20))), 8);
        CHECK_SAME(sum(file), known.file); // or it is another song
        CHECK_SAME(sum(counted.data), known.sound);
    }
}

TEST(aac_a_jump_gives_what_a_straight_reading_gives_noise_included)
{
    for (const Tools &tools : { Tools {}, Tools { .noise = true } }) {
        const Song song = makeSong(44100, kArrangements[1], 40, 5, tools);
        const Bytes file = song.mp4(), alone = adts(song);
        proveJumps(file, whole(file, song));
        proveJumps(alone, whole(alone, song));
    }
}

// A list may call its first packets as large as the whole file. They are looked at to find out what the file is, and none of them is
// loaded for that which is larger than a packet of AAC can be.
TEST(aac_no_more_is_loaded_than_a_packet_can_have)
{
    for (const size_t size : { size_t(6144), size_t(6145), size_t(1) << 20 }) {
        const Case what(std::to_string(size) + " bytes");
        Song song = makeSong(44100, kArrangements[1], 12, 8);
        for (size_t i = 0; i < 5; ++i)
            song.packets[i].resize(size);
        MemoryReader reader(song.mp4());
        Contents contents;
        Reason reason;
        CHECK(openContainer(reader, 0, contents, reason) != nullptr);
        CHECK_SAME(contents.setup.size() > 5 * 6144, size == 6144);
        CHECK(contents.setup.size() < 6 * 6144);
    }
    // While it plays: such a packet is what a damaged one is.
    const auto heard = [](const Bytes &file, size_t &most) {
        Reason reason;
        const auto track = Track::open(std::make_unique<Asked>(file, most), reason);
        CHECK(track != nullptr);
        const Bytes got = readOn(*track);
        return std::tuple { got, track->gaps(), track->ending().text };
    };
    for (const size_t one : { size_t(0), size_t(20), size_t(39) }) { // behind the last one the song is over, and that is told
        const Case what("packet " + std::to_string(one));
        Song song = makeSong(44100, kArrangements[1], 40, 12, { .level = 5e3 });
        size_t most = 0, no = 0;
        song.packets[one].resize(size_t(1) << 20);
        const auto large = heard(song.mp4(), most);
        std::fill(song.packets[one].begin(), song.packets[one].end(), uint8_t(0xFF));
        song.packets[one].resize(100);
        const auto damaged = heard(song.mp4(), no);
        CHECK_SAME(std::get<1>(large).size(), size_t(one < 39));
        CHECK_SAME(std::get<2>(large).empty(), one < 39);
        CHECK(large == damaged);
        CHECK(most < size_t(1) << 17);
    }
    Song song = makeSong(44100, kArrangements[1], 40, 12, { .level = 5e3 });
    const Bytes as = whole(song.mp4(), song);
    song.packets[20].resize(6144); // behind its sound there is nothing but zeros
    CHECK(whole(song.mp4(), song) == as);
}

TEST(aac_in_a_file_of_its_own)
{
    for (const uint32_t number : { 0u, 1u, 5u, 6u }) {
        const Song song = makeSong(48000, kArrangements[number], 24, number + 2, { .narrow = number > 0 });
        const Case at("arrangement " + std::to_string(kArrangements[number].number));
        prove(adts(song), song);
        prove(adts(song, true), song);
        prove(adts(song, false, 2), song);
        prove(adts(song, true, 3), song);
        // Between tags, and with junk in front that is not a frame.
        prove(joined({ Writer().text("ID3").be(0x0400, 2).be(0, 1).be(100, 4).data, Bytes(100, 0xFF), adts(song),
                       Writer().text("TAG").bytes(Bytes(125, 0xFF)).data }), song);
        prove(joined({ Bytes(1234, 0xFF), adts(song) }), song);
    }
}

TEST(aac_a_look_at_a_file_of_its_own_is_near_its_length_and_what_plays_it_has_it)
{
    for (const uint32_t parts : { 1u, 2u }) { // packets in a frame
        const Case at(std::to_string(parts) + " packets in a frame");
        const Bytes once = adts(makeSong(48000, kArrangements[1], 24, 7, { .level = 1e3 }), parts == 2, parts);
        Writer file;
        while (file.data.size() < 300000)
            file.bytes(once);
        const Probed is = proveGuess(file.data, 0.1), tagged = looked(joined({ id3Tag(3, { textFrame("TITLE=x") }), file.data }));
        CHECK(tagged.guessed);
        CHECK_SAME(tagged.frames, is.frames);
        CHECK_SAME(tagged.packed, is.packed);
    }
}

TEST(aac_speakers_that_are_told_one_by_one)
{
    const Part center { 0, { 2 }, 3 }, front { 1, { 0, 1 }, 1 }, low { 3, { 3 }, 2 };
    const Part firstPair { 1, { 6, 7 }, 7 }, secondPair { 1, { 4, 5 }, 4 };
    // The elements come in another order than they are told in, so only their numbers say which is which.
    const std::vector<Arrangement> all {
        { 0, 0x63F, { low, secondPair, front, firstPair, center }, program({ { center, front }, { firstPair }, { secondPair } }, { 2 }) },
        { 0, 0x63F, { secondPair, center, firstPair, low, front }, program({ { center, front }, {}, { firstPair, secondPair } }, { 2 }) },
        { 0, 0xFF, { front, firstPair, center, low, secondPair }, program({ { center, firstPair, front }, {}, { secondPair } }, { 2 }) },
        { 0, 0x33, { { 1, { 2, 3 }, 6 }, front }, program({ { front }, {}, { { 1, {}, 6 } } }, {}) },
        { 0, 0x107, { { 0, { 3 }, 8 }, front, center }, program({ { center, front }, {}, { { 0, {}, 8 } } }, {}) },
        { 0, 0x603, { { 1, { 2, 3 }, 6 }, front }, program({ { front }, { { 1, {}, 6 } }, {} }, {}) },
    };
    for (size_t i = 0; i < all.size(); ++i) {
        const Case at("arrangement " + std::to_string(i));
        const Song song = makeSong(44100, all[i], 8, i + 1);
        prove(song.mp4(), song);
        const Song inside = makeSong(44100, all[i], 8, i + 1, { .narrow = true }, true);
        prove(adts(inside), inside);
    }
    const Arrangement twice { 0, 0x4, { { 0, { 0 }, 3 } }, program({ { center, { 0, {}, 9 } }, {}, {} }, {}) };
    refused(makeSong(44100, twice, 8, 2).mp4(), Fault::Unsupported);
}

TEST(aac_noise_has_the_loudness_it_was_told)
{
    Drawer drawer(44100, 3, { .onlyNoise = true });
    const AacBands bands(44100);
    double all = 0;
    for (int round = 0; round < 40; ++round) {
        BitWriter out;
        Drawn drawn;
        drawer.single(out, drawn);
        Bits in(out.bytes.data(), out.bytes.size());
        AacChannel channel;
        CHECK(channel.read(in, bands, nullptr));
        channel.addNoise(bands, uint64_t(round) * 1000 + 1);
        const std::vector<double> first(std::begin(channel.spectrum), std::end(channel.spectrum));
        channel.eachBand(bands, [&](uint32_t group, uint32_t band, uint32_t begin, uint32_t end) {
            double energy = 0;
            for (uint32_t i = begin; i < end; ++i)
                energy += first[i] * first[i], all += first[i] / std::pow(2.0, 0.25 * drawn.factors[group][band]);
            const double told = std::pow(2.0, 0.5 * drawn.factors[group][band]);
            CHECK(std::abs(energy / told - 1) < 1e-9);
        });
        channel.addNoise(bands, uint64_t(round) * 1000 + 2);
        double alike = 0, size = 0;
        for (size_t i = 0; i < first.size(); ++i)
            alike += first[i] * channel.spectrum[i], size += first[i] * first[i];
        CHECK(std::abs(alike) < 0.5 * size); // another seed, another noise
    }
    CHECK(std::abs(all) < 400); // as often above zero as below: otherwise it would be thousands
}

TEST(aac_the_same_noise_in_both_channels_where_the_file_says_so)
{
    for (const bool alike : { true, false }) {
        const Song song = makeSong(44100, kArrangements[1], 12, 9, { .onlyNoise = true, .alike = alike });
        const Bytes got = whole(song.mp4(), song);
        double both = 0, left = 0, right = 0;
        for (size_t i = 0; i < got.size() / 8; ++i) {
            const double l = valueAt(got, SampleType::F32, 2 * i), r = valueAt(got, SampleType::F32, 2 * i + 1);
            both += l * r, left += l * l, right += r * r;
        }
        const double correlation = both / std::sqrt(left * right);
        const Case at("correlation " + std::to_string(correlation));
        CHECK(left > 0 && right > 0);
        CHECK(alike ? correlation > 0.5 : std::abs(correlation) < 0.1); // the same noise, but each band at its own level
    }
}

TEST(aac_the_encoders_delay_and_the_end_come_from_every_place_that_tells_them)
{
    const Song song = makeSong(44100, kArrangements[1], 30, 8);
    const int64_t all = 30 * 1024;
    prove(song.mp4(), song);
    prove(song.mp4({ .tablesFirst = true, .skipped = 2112 }), song, 2112, all - 2112);
    const std::string note = " 00000000 00000840 000001C2 0000000000006DFE 00000000 00000000"; // 2112 in front, 450 behind
    prove(song.mp4({ .tablesFirst = true, .note = note }), song, 2112, 28158);
    prove(song.mp4({ .note = note }), song, 2112, 28158);
    prove(song.mp4({ .skipped = 2112, .note = note }), song, 2112, 28158);
    for (const char *const nothing : { " 00000000", " No numbers here, only text that is as long as they would be." })
        prove(song.mp4({ .note = nothing }), song);
    // Without a note the edit's end counts, where it leaves out more than what its units cannot say.
    prove(song.mp4({ .skipped = 1024, .kept = 28224 }), song, 1024, 28224);
    prove(song.mp4({ .kept = 28224 }), song, 0, 28224);
    prove(song.mp4({ .skipped = 1024, .kept = all - 1025, .clock = 44100 }), song, 1024, all - 1025);
    prove(song.mp4({ .skipped = 1024, .kept = 28224, .inPieces = true }), song, 1024, all - 1024);
    // The table says that the last packet is not needed to its end.
    prove(makeMp4(song.packed(300), song.described(), { .tablesFirst = true, .skipped = 1024 }), song, 1024, all - 1024 - 724);
    proveJumps(song.mp4({ .note = note }), whole(song.mp4({ .note = note }), song));

    // One encoder only leaves its name in the first packet.
    Song named = song;
    BitWriter out;
    out.put(6, 3), out.put(14, 4), out.put(0, 9);
    for (const char letter : std::string("libfaac 1.30"))
        out.put(uint8_t(letter), 8);
    out.put(0, 7);
    for (int i = 0; i < 7; ++i) // empty ones, up to a whole number of bytes
        out.put(6, 3), out.put(0, 4);
    for (const uint8_t byte : song.packets[0])
        out.put(byte, 8);
    named.packets[0] = out.bytes;
    prove(named.mp4(), song, 1024, all - 1024);
    prove(named.mp4({ .skipped = 2112 }), song, 2112, all - 2112);
    prove(named.mp4({ .note = note }), song, 2112, 28158);
    Song small = makeSong(44100, kArrangements[1], 30, 8, { .narrow = true });
    out.bytes.resize(21);
    out.bytes.insert(out.bytes.end(), small.packets[0].begin(), small.packets[0].end());
    named = small;
    named.packets[0] = out.bytes;
    prove(adts(named), small, 1024, all - 1024);
    proveJumps(adts(named), whole(adts(named), small));
}

TEST(aac_other_kinds_of_it_are_refused_in_words)
{
    const auto described = [](std::initializer_list<std::pair<uint32_t, uint32_t>> bits) {
        BitWriter out;
        for (const auto &[value, n] : bits)
            out.put(value, n);
        Song song = makeSong(44100, kArrangements[1], 6, 2);
        song.description = out.bytes;
        return song;
    };
    prove(described({ { 2, 5 }, { 4, 4 }, { 2, 4 }, { 0, 3 } }).mp4(), described({ { 2, 5 }, { 4, 4 }, { 2, 4 }, { 0, 3 } }));
    refused(described({ { 1, 5 }, { 4, 4 }, { 2, 4 }, { 0, 3 } }).mp4(), Fault::Unsupported);          // Main
    refused(described({ { 2, 5 }, { 4, 4 }, { 2, 4 }, { 4, 3 } }).mp4(), Fault::Unsupported);          // packets of 960
    refused(described({ { 31, 5 }, { 10, 6 }, { 4, 4 }, { 2, 4 }, { 0, 3 } }).mp4(), Fault::Unsupported); // USAC
    refused(described({ { 2, 5 }, { 4, 4 }, { 9, 4 }, { 0, 3 } }).mp4(), Fault::Unsupported);          // no such arrangement
    refused(described({ { 2, 5 }, { 13, 4 }, { 2, 4 }, { 0, 3 } }).mp4(), Fault::Damaged);             // no such rate
    const Song song = makeSong(44100, kArrangements[1], 6, 2);
    refused(adts(song, false, 1, 0), Fault::Unsupported);
    Packed other = song.packed();
    CHECK_SAME(int(other.config[13]), 0x40);
    other.config[13] = 0x6B; // MP3 in MP4
    refused(makeMp4(other, song.described()), Fault::Unsupported);

    // Channels that are mixed into others.
    Song told = song;
    BitWriter out;
    out.put(2, 3);
    for (const uint8_t byte : song.packets[0])
        out.put(byte, 8);
    std::fill(told.packets.begin(), told.packets.begin() + 5, out.bytes);
    refused(told.mp4(), Fault::Unsupported);
    refused(adts(told), Fault::Unsupported);
    // Damage may look like that, too: where the next packet is as it should be, and later in a song.
    std::copy_n(song.packets.begin() + 1, 4, told.packets.begin() + 1);
    for (const Bytes &file : { told.mp4(), adts(told) }) {
        Reason nothing;
        const auto played = openTrack(file, nothing);
        CHECK(played != nullptr);
        checkBridged(*played, readOn(*played), whole(song.mp4(), song));
        CHECK(!played->ending().failed());
        CHECK(played->gaps() == (std::vector<Gap> { { 0, 2 * 1024, true } }));
    }
    told = makeSong(44100, kArrangements[1], 12, 15);
    const Bytes good = whole(told.mp4(), told);
    told.packets[5] = told.packets[11] = Bytes(out.bytes.begin(), out.bytes.begin() + 40);
    Reason reason;
    const auto track = openTrack(told.mp4(), reason);
    CHECK(track != nullptr);
    checkBridged(*track, readOn(*track), good);
    CHECK(track->ending().fault == Fault::Damaged);
    CHECK(track->gaps() == (std::vector<Gap> { { 5 * 1024, 2 * 1024, true } }));
}

TEST(aac_a_damaged_packet_is_silent_as_long_as_it_was_and_the_song_goes_on)
{
    const Song song = makeSong(44100, kArrangements[1], 40, 12, { .level = 5e3 });
    const Song longer = makeSong(8000, kArrangements[0], 110, 4, { .level = 5e3 });
    const Bytes file = song.mp4(), second = longer.mp4();
    const auto leaning = [](std::vector<Mark> marks) { // every packet needs the one before it
        for (size_t i = 0; i + 2 < marks.size(); ++i)
            marks[i].lean = 1024;
        return marks;
    };
    const std::vector<Mark> marks = leaning(marksOf(song.packed(), file));
    proveGaps(file, whole(file, song), marks, { .gone = false, .other = 8 });
    proveLimit(second, whole(second, longer), marksOf(longer.packed(), second));

    // In a file of its own the frames' headers say where each one is.
    const Bytes alone = adts(song);
    std::vector<Mark> frames { { 0, 0 } };
    for (const Bytes &packet : song.packets)
        frames.push_back({ frames.back().at + packet.size() + 7, frames.back().frame + 1024 });
    proveGaps(alone, whole(alone, song), leaning(frames), { .head = false, .gone = false, .other = 8 });
    // Without its header nobody knows how many frames were there: the song closes up, and that is told. The packet behind it
    // leans on it and is silent.
    Reason reason;
    const auto track = openTrack(destroyed(alone, frames[7].at, frames[8].at), reason);
    CHECK(track != nullptr);
    const Bytes got = readOn(*track), all = whole(alone, song);
    CHECK(!track->ending().failed());
    CHECK_SAME(track->gaps().size(), size_t(1));
    CHECK(!track->gaps()[0].exact);
    CHECK_SAME(track->gaps()[0].frame, frames[7].frame);
    CHECK_SAME(track->gaps()[0].frames, int64_t(1024));
    checkBridged(*track, got, all);
    const int64_t behind = frames[8].frame + 441; // the sound has faded in
    checkBytes(slice(got, 8, behind, 100000), slice(all, 8, behind + 1024, 100000), 8, "behind the gap");
}

TEST(aac_a_packet_that_does_not_end_where_its_sound_ends_is_damaged)
{
    const Song song = makeSong(44100, kArrangements[1], 12, 15);
    const auto more = [&song](size_t from, size_t to, uint8_t what) {
        Song other = song;
        for (size_t i = from; i < to; ++i)
            other.packets[i].insert(other.packets[i].end(), { 0, what });
        return other;
    };
    prove(more(0, 12, 0).mp4(), song);    // zeros are nothing
    prove(more(0, 12, 0x5A).mp4(), song); // an encoder that always does it
    Song often = more(0, 12, 0x5A);       // or nearly always
    often.packets[2] = song.packets[2];
    prove(often.mp4(), song);
    for (const size_t one : { size_t(0), size_t(5) }) { // the first packet alone proves no habit
        const Case at("packet " + std::to_string(one));
        Reason reason;
        const auto track = openTrack(more(one, one + 1, 0x5A).mp4(), reason);
        CHECK(track != nullptr);
        checkBridged(*track, readOn(*track), whole(song.mp4(), song));
        CHECK(track->gaps() == (std::vector<Gap> { { int64_t(one) * 1024, 2 * 1024, true } }));
    }
}

TEST(aac_a_song_whose_packets_are_all_far_louder_than_music_plays_as_it_says)
{
    // As a program makes it that changes a file's own gain: no music needs that, but every packet is right.
    const Song song = makeSong(44100, kArrangements[1], 40, 6, { .level = 2e4 });
    double highest = 0;
    for (const double value : song.sound)
        highest = std::max(highest, std::abs(value));
    note("it goes to " + std::to_string(highest) + " times full scale");
    CHECK(highest > 4 && highest < 16);
    prove(song.mp4(), song);
}

TEST(aac_what_would_be_far_too_loud_is_damaged)
{
    for (const double level : { 3e4, 3e8 }) {
        const Song song = makeSong(44100, kArrangements[1], 12, 6, { .level = level });
        Reason reason;
        const auto track = openTrack(song.mp4(), reason);
        CHECK(track != nullptr);
        const Bytes got = readOn(*track);
        int64_t lost = track->frames() - int64_t(got.size() / track->format().frameBytes());
        for (const Gap &gap : track->gaps())
            lost += gap.frames;
        CHECK(level > 1e6 ? lost > 6 * 1024 : lost == 0); // some packets have next to nothing in them
        for (size_t i = 0; i < got.size() / 4; ++i)
            CHECK(std::abs(valueAt(got, SampleType::F32, i)) <= 16);
    }
}

TEST(aac_cut_and_broken_files_harm_nobody)
{
    const Song song = makeSong(44100, kArrangements[1], 40, 21, { .noise = true });
    const Song wide = makeSong(48000, kArrangements[5], 10, 22, { .noise = true, .narrow = true });
    const Bytes file = song.mp4(), alone = adts(song);
    proveCuts(file, whole(file, song));
    proveCuts(alone, whole(alone, song));
    size_t tenth = 0; // in the middle of a frame's header, too
    for (size_t i = 0; i < 10; ++i)
        tenth += song.packets[i].size() + 7;
    for (size_t more = 1; more < 7; ++more) {
        Reason reason;
        const auto track = openTrack(Bytes(alone.begin(), alone.begin() + ptrdiff_t(tenth + more)), reason);
        CHECK(track != nullptr);
        CHECK_SAME(track->frames(), int64_t(10 * 1024));
        readOn(*track);
        CHECK(track->ending().fault == Fault::CutShort);
    }
    survive(file, 12000);
    survive(alone, 12000);
    survive(adts(wide, true, 2), 8000);
    const Part front { 1, { 0, 1 }, 1 }, back { 1, { 2, 3 }, 6 };
    const Arrangement four { 0, 0x33, { front, back }, program({ { front }, {}, { back } }, {}) };
    survive(adts(makeSong(32000, four, 8, 3, { .noise = true }, true)), 8000);
}
