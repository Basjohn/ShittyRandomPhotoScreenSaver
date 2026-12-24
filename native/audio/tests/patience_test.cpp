// How long the core looks for something in a file, how long it waits for a drive, and how much memory a small file may have.
#include <chrono>

#include "../src/base/digest.h"
#include "../src/codecs/vorbis_books.h"
#include "../src/containers/container.h"
#include "../src/measure.h"
#include "event_view.h"
#include "mp4.h"
#include "player.h"

using namespace srpss_audio;
using namespace test;
using Phase = State::Phase;

namespace {

constexpr int64_t kSecond = 48000;
constexpr uint64_t kMost = 64 * 1024 * 1024; // that a search may be given, and 32 times the file

const std::atomic<bool> kNoStop { false };

// Waits until that is so, and fails when it takes too long for a computer that is only busy.
template <typename Is>
void soon(const char *what, const Is &is)
{
    const auto until = std::chrono::steady_clock::now() + std::chrono::seconds(20);
    while (!is()) {
        if (std::chrono::steady_clock::now() > until)
            fail(what, 0, "does not come");
        std::this_thread::yield();
    }
}

// Counts what it gives. A search that would never end is ended here, and said to be a drive's fault.
class MeteredReader final : public Reader {
public:
    MeteredReader(Bytes data, uint64_t &given) : inner_(std::move(data)), given_(given) { }
    uint64_t size() const override { return inner_.size(); }
    bool failed() const override { return given_ > 8 * kMost; }
    size_t read(uint64_t at, void *to, size_t n) override
    {
        const size_t got = failed() ? 0 : inner_.read(at, to, n);
        given_ += got;
        return got;
    }

private:
    MemoryReader inner_;
    uint64_t &given_;
};

// The two checksums of FLAC's frames.
uint32_t flacSum(const Bytes &data, uint32_t poly, int bits)
{
    uint32_t sum = 0;
    for (const uint8_t byte : data) {
        sum ^= uint32_t(byte) << (bits - 8);
        for (int i = 0; i < 8; ++i)
            sum = (sum << 1) ^ (sum >> (bits - 1) & 1 ? poly : 0);
        sum &= (1u << bits) - 1;
    }
    return sum;
}

// A FLAC file's beginning: 44.1 kHz, up to `longest` frames in a packet, and so many together, 0: it does not say.
Bytes flacHead(uint32_t channels, uint32_t bits, uint32_t longest, uint64_t frames)
{
    return Writer().text("fLaC").be(0x80, 1).be(34, 3).be(16, 2).be(longest, 2).be(0, 6)
        .be((uint64_t(44100) << 44) | (uint64_t(channels - 1) << 41) | (uint64_t(bits - 1) << 36) | frames, 8).be(0, 16).data;
}

// A disk that gives nothing from one byte on for a while: so many times whoever asks for it gets nothing.
struct Drive {
    uint64_t lost = UINT64_MAX;
    int misses = 0;
    bool isOther = false; // another file lies there when somebody tries again
    std::atomic<int> asked { 0 }, tried { 0 };
};

class TiredReader final : public Reader {
public:
    TiredReader(Bytes data, std::shared_ptr<Drive> drive) : inner_(std::move(data)), drive_(std::move(drive)) { }
    uint64_t size() const override { return inner_.size(); }
    bool failed() const override { return failed_; }
    bool canTry() const override { return tries_ < kTries; }
    bool again() override
    {
        ++drive_->tried;
        if (drive_->isOther)
            tries_ = kTries;
        if (!canTry())
            return false;
        ++tries_;
        failed_ = false;
        return true;
    }
    size_t read(uint64_t at, void *to, size_t n) override
    {
        if (at >= size() || n == 0)
            return 0;
        n = size_t(std::min<uint64_t>(n, size() - at));
        if (at + n <= drive_->lost)
            return inner_.read(at, to, n);
        ++drive_->asked;
        if (!failed_ && drive_->misses == 0) {
            tries_ = 0;
            return inner_.read(at, to, n);
        }
        if (!failed_)
            --drive_->misses;
        failed_ = true;
        return at < drive_->lost ? inner_.read(at, to, size_t(drive_->lost - at)) : 0;
    }

private:
    MemoryReader inner_;
    const std::shared_ptr<Drive> drive_;
    bool failed_ = false;
    int tries_ = 0;
};

std::unique_ptr<Reader> onDrive(const Bytes &file, const std::shared_ptr<Drive> &drive)
{
    return std::make_unique<Stoppable>(std::make_unique<TiredReader>(file, drive), Reading { kNoStop });
}

// Silence as MP3 at 128 kbit/s, at 44.1 or 48 kHz, without its encoder's notes.
Bytes silentMp3(size_t frames, bool isFaster)
{
    const size_t each = isFaster ? 384 : 417;
    Bytes file(frames * each, 0);
    for (size_t at = 0; at < file.size(); at += each)
        file[at] = 0xFF, file[at + 1] = 0xFB, file[at + 2] = isFaster ? 0x94 : 0x90;
    return file;
}

// Behind the end of the file there are zeros, so that whoever counts its frames comes to no end. A test that has failed does.
class EndlessReader final : public Reader {
public:
    bool failed() const override { return std::chrono::steady_clock::now() > gives_; }
    EndlessReader(Bytes data, std::shared_ptr<std::atomic<int>> reads) : inner_(std::move(data)), reads_(std::move(reads)) { }
    uint64_t size() const override { return uint64_t(1) << 40; }
    size_t read(uint64_t at, void *to, size_t n) override
    {
        if (failed())
            return 0;
        ++*reads_;
        std::memset(to, 0, n);
        inner_.read(at, to, n);
        return n;
    }

private:
    MemoryReader inner_;
    const std::shared_ptr<std::atomic<int>> reads_;
    const std::chrono::steady_clock::time_point gives_ = std::chrono::steady_clock::now() + std::chrono::seconds(30);
};

// Bits as Vorbis packs them, the lowest first.
class LowBits {
public:
    Bytes data;
    LowBits &add(uint64_t value, uint32_t bits)
    {
        for (uint32_t i = 0; i < bits; ++i, ++count_) {
            if (count_ % 8 == 0)
                data.push_back(0);
            data.back() |= uint8_t((value >> i & 1) << (count_ % 8));
        }
        return *this;
    }

private:
    uint64_t count_ = 0;
};

// The third header of a Vorbis stream that names so many books of eight million words, and nothing behind them.
Bytes greedyBooks(uint32_t books)
{
    constexpr uint32_t kWords = (1u << 23) - 1;
    LowBits bits;
    bits.add(books - 1, 8);
    for (uint32_t i = 0; i < books; ++i)
        bits.add(0x564342, 24).add(1, 16).add(kWords, 24).add(1, 1).add(22, 5).add(kWords, 23).add(0, 4);
    return Writer().text("\x05vorbis").bytes(bits.data).data;
}

} // namespace

TEST(a_search_that_leads_nowhere_ends_and_the_file_is_damaged)
{
    // Nothing but heads of frames whose checksum is right. Each could be the one of a frame of 2.6 MB.
    Bytes head { 0xFF, 0xF8, 0xF9, 0x7E, 5 };
    head.push_back(uint8_t(flacSum(head, 0x07, 8)));
    Bytes file = flacHead(8, 32, 65535, 0);
    while (file.size() < 512 * 1024)
        file.insert(file.end(), head.begin(), head.end());
    uint64_t given = 0;
    Reason reason;
    CHECK(Track::open(std::make_unique<Stoppable>(std::make_unique<MeteredReader>(file, given), Reading { kNoStop }), reason) == nullptr);
    const Case at("given " + std::to_string(given) + " bytes");
    CHECK_SAME(int(reason.fault), int(Fault::Damaged));
    CHECK(given > kMost); // nothing else has ended it
    CHECK(given < kMost + 32 * file.size() + 4 * 1024 * 1024);
}

TEST(a_search_through_empty_pages_ends_too)
{
    const auto page = [](const Bytes &body, uint32_t number, uint8_t flags, uint64_t place) {
        Writer out;
        out.text("OggS").le(0, 1).le(flags, 1).le(place, 8).le(77, 4).le(number, 4).le(0, 4).le(1, 1).le(body.size(), 1).bytes(body);
        uint32_t sum = 0;
        for (const uint8_t byte : out.data) {
            sum ^= uint32_t(byte) << 24;
            for (int i = 0; i < 8; ++i)
                sum = (sum << 1) ^ (sum >> 31 ? 0x04C11DB7u : 0u);
        }
        for (int i = 0; i < 4; ++i)
            out.data[size_t(22 + i)] = uint8_t(sum >> (8 * i));
        return out.data;
    };
    Writer file; // pages on which nothing ends, and a wrong byte before and behind them
    file.bytes(page(Writer().text("OpusHead").le(1, 1).le(2, 1).le(312, 2).le(48000, 4).le(0, 3).data, 0, 2, 0));
    file.bytes(page(Writer().text("OpusTags").le(0, 8).data, 1, 0, 0)).bytes(page({}, 2, 0, UINT64_MAX)).le(7, 1);
    for (uint32_t number = 3; file.data.size() < 1024 * 1024; ++number)
        file.bytes(page({}, number, 0, UINT64_MAX));
    file.le(7, 1);
    uint64_t given = 0;
    Reason reason;
    CHECK(Track::open(std::make_unique<Stoppable>(std::make_unique<MeteredReader>(file.data, given), Reading { kNoStop }), reason) == nullptr);
    const Case at("given " + std::to_string(given) + " bytes");
    CHECK_SAME(int(reason.fault), int(Fault::Damaged));
    CHECK(given > kMost); // nothing else has ended it
    CHECK(given < kMost + 32 * file.data.size() + 4 * 1024 * 1024);
}

TEST(a_long_silence_in_small_frames_is_no_search_that_leads_nowhere)
{
    constexpr uint32_t kFrames = 5200; // 64 KB: a jump into it goes through all of them, from the first one on
    Bytes file = flacHead(1, 16, 4096, 5); // it says a wrong length, so every frame is looked at
    for (uint32_t number = 0; number < kFrames; ++number) {
        Bytes frame { 0xFF, 0xF8, 0xC9, 0x08 };
        if (number < 0x80)
            frame.push_back(uint8_t(number));
        else if (number < 0x800)
            frame.insert(frame.end(), { uint8_t(0xC0 | number >> 6), uint8_t(0x80 | (number & 63)) });
        else
            frame.insert(frame.end(), { uint8_t(0xE0 | number >> 12), uint8_t(0x80 | (number >> 6 & 63)), uint8_t(0x80 | (number & 63)) });
        frame.push_back(uint8_t(flacSum(frame, 0x07, 8)));
        frame.insert(frame.end(), 3, 0); // one value for all of it
        const uint32_t sum = flacSum(frame, 0x8005, 16);
        frame.push_back(uint8_t(sum >> 8)), frame.push_back(uint8_t(sum));
        file.insert(file.end(), frame.begin(), frame.end());
    }
    uint64_t given = 0;
    Stoppable reader(std::make_unique<MeteredReader>(file, given), Reading { kNoStop });
    Contents contents;
    Reason reason;
    const auto container = openContainer(reader, 0, contents, reason);
    CHECK(container != nullptr);
    CHECK_SAME(contents.frames, int64_t(kFrames) * 4096);
    CHECK(given > kMost + 32 * file.size()); // more than one search may be given
    const uint64_t before = given;
    CHECK(!container->seek(int64_t(kFrames - 1) * 4096).failed());
    CHECK(given > before);
}

TEST(each_jump_and_each_good_packet_begins_another_search)
{
    struct Finds final : Reader {
        Finds(Bytes data, int &counted) : inner(std::move(data)), finds(counted) { }
        uint64_t size() const override { return inner.size(); }
        size_t read(uint64_t at, void *to, size_t n) override { return inner.read(at, to, n); }
        void anew() override { ++finds; }
        MemoryReader inner;
        int &finds;
    };
    const Sound sound = makeLoud(48000, 2, 16, kSecond);
    int finds = 0;
    Reason reason;
    const auto track = Track::open(std::make_unique<Finds>(makeWav(sound), finds), reason);
    CHECK(track != nullptr);
    readOn(*track, 7, 24000);
    CHECK(finds > 1);
    const int before = finds;
    track->seek(100);
    CHECK_SAME(finds, before + 1);

    // And that is what it is good for: together these are more than one search may be given.
    uint64_t given = 0;
    Stoppable reader(std::make_unique<MeteredReader>(Bytes(1024 * 1024, 1), given), Reading { kNoStop });
    Bytes part(reader.size());
    for (int i = 0; i < 200; ++i, reader.anew())
        CHECK_SAME(reader.read(0, part.data(), part.size()), part.size());
    CHECK(!reader.failed());
    size_t times = 0;
    while (reader.read(0, part.data(), part.size()) > 0)
        ++times;
    CHECK(reader.failed() && reader.trouble().fault == Fault::Damaged);
    CHECK_SAME(times, size_t(64 + 32 + 1));
    reader.anew();
    CHECK(!reader.failed());
    CHECK_SAME(reader.read(0, part.data(), part.size()), part.size());
}

TEST(a_drive_that_is_back_at_once_costs_no_sound_in_any_format)
{
    for (const FileKind &kind : fileKinds()) {
        const Sound sound = makeLoud(48000, 2, 16, kind.name == "AAC" ? 60000 : 4 * kSecond);
        const Bytes file = kind.make(sound, {}), whole = unpacked(file);
        for (const double part : { 0.0, 0.3, 0.6, 0.95 })
            for (const bool open : { false, true }) { // it is away while the file is opened, or after that
                const Case at(kind.name + ", from " + std::to_string(part) + " of it on" + (open ? ", once it is open" : ""));
                const auto drive = std::make_shared<Drive>();
                const auto lost = uint64_t(double(file.size()) * part);
                if (!open)
                    drive->lost = lost, drive->misses = 1;
                Reason reason;
                const auto track = Track::open(onDrive(file, drive), reason);
                CHECK(track != nullptr);
                if (open)
                    drive->lost = lost, drive->misses = 1;
                CHECK(readOn(*track) == whole);
                CHECK(!track->ending().failed() && track->gaps().empty());
                CHECK(open || drive->tried.load() == 1);
            }
        const auto drive = std::make_shared<Drive>();
        drive->lost = file.size() / 2, drive->misses = 1;
        TiredReader once(file, drive);
        MemoryReader good(file);
        const auto measured = measure(once, 100, kNoStop), wanted = measure(good, 100, kNoStop);
        const Case at(kind.name + ", measured");
        CHECK(!measured->trouble.failed() && measured->frames == wanted->frames);
        CHECK(measured->waveform == wanted->waveform && measured->packets == wanted->packets);
    }
}

TEST(a_drive_that_is_back_after_a_moment_is_waited_for_and_it_is_said)
{
    const Sound sound = makeLoud(48000, 2, 16, 2 * kSecond);
    const Bytes file = makeWav(sound);
    const auto drive = std::make_shared<Drive>();
    drive->lost = file.size() / 2, drive->misses = 2; // at once, and after a second
    Player player;
    const auto open = [&](Reason &) { return std::make_unique<TiredReader>(file, drive); };
    player.engine.command({ ++player.number, Kind::Track, 1, 0, open, 1.0, false, {} });
    player.send(Kind::Play);
    soon("the waiting", [&] { return player.state().waiting && player.engine.settled(false); });
    const State during = player.state();
    CHECK(during.track == 1 && during.phase != Phase::Ended);
    // From here on nobody asks for the state: whoever does knows it, and then it is no news any more.
    soon("the news", [&] { return isSet(player.engine.event()); });
    CHECK(!player.state().waiting);
    const Bytes got = player.run(2 * kSecond);
    checkBytes(got, sound.stored(), 4, "the song");
    const State state = player.state();
    CHECK(state.gaps.empty() && state.stalls == 0);
    CHECK(!state.results.back().reason.failed());
    player.clean();
}

TEST(a_drive_that_stays_away_ends_the_song_after_three_more_tries)
{
    const Bytes file = makeWav(makeLoud(48000, 2, 16, kSecond));
    for (const bool isOther : { false, true }) { // nothing can be read there, or it is not the same file any more
        const Case at(isOther ? "another file" : "no file");
        const auto drive = std::make_shared<Drive>();
        drive->lost = file.size() / 2, drive->misses = 100, drive->isOther = isOther;
        Reason reason;
        const auto began = std::chrono::steady_clock::now();
        const auto track = Track::open(onDrive(file, drive), reason);
        CHECK(track != nullptr);
        const Bytes got = readOn(*track);
        const auto took = std::chrono::steady_clock::now() - began;
        CHECK(got.size() <= file.size() / 2 && got.size() > file.size() / 3);
        CHECK_SAME(int(track->ending().fault), int(Fault::CannotRead));
        CHECK_SAME(drive->tried.load(), isOther ? 1 : kTries);
        CHECK_SAME(100 - drive->misses, isOther ? 1 : 1 + kTries);
        CHECK_SAME(took < std::chrono::seconds(3), isOther); // which nobody waits for
        track->seek(0); // it is asked for nothing more, and nobody waits any more
        readOn(*track);
        CHECK_SAME(100 - drive->misses, isOther ? 1 : 1 + kTries);
    }
}

TEST(whoever_is_stopped_waits_for_no_drive)
{
    const Bytes file = makeWav(makeLoud(48000, 2, 16, kSecond));
    const auto drive = std::make_shared<Drive>();
    drive->lost = file.size() / 2, drive->misses = 100;
    std::atomic<bool> stop { false };
    std::chrono::steady_clock::time_point stopped;
    std::thread somebody([&] {
        while (drive->tried.load() < 1) // from here on it waits for a second
            std::this_thread::yield();
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
        stopped = std::chrono::steady_clock::now();
        stop.store(true);
    });
    TiredReader reader(file, drive);
    const bool found = measure(reader, 100, stop).has_value();
    const auto ended = std::chrono::steady_clock::now();
    somebody.join();
    CHECK(!found);
    CHECK_SAME(drive->tried.load(), 1);
    CHECK(ended - stopped < std::chrono::milliseconds(500));
}

TEST(the_song_that_is_heard_comes_before_a_look_at_its_next_part)
{
    const Bytes file = joined(silentMp3(800, false), silentMp3(200, true)); // 21 seconds, and another rate behind them
    // A song and a deck that plays it. So many looks at its next part come to no end, the others do.
    struct Playing {
        Playing(const Bytes &data, int endless)
            : song(std::make_shared<Song>(uint64_t(1), [this, data, endless](Reason &) -> std::unique_ptr<Reader> {
                  if (const int before = opened++; before > 0 && before <= endless)
                      return std::make_unique<EndlessReader>(data, reads);
                  return std::make_unique<MemoryReader>(data);
              })),
              deck(std::make_unique<Deck>(song, 0, mixer, control))
        {
            soon("the look at the next part", [this] { return reads->load() > 50; });
        }
        int64_t held()
        {
            bool all = false;
            return deck->waiting(all);
        }
        std::atomic<int> opened { 0 };
        const std::shared_ptr<std::atomic<int>> reads = std::make_shared<std::atomic<int>>(0);
        Bell mixer, control;
        std::shared_ptr<Song> song;
        std::unique_ptr<Deck> deck;
    };
    {
        const Case at("a jump");
        Playing playing(file, 1);
        playing.deck->seek(10 * 44100);
        soon("the place of the jump", [&] { return playing.held() > 3 * 44100; });
        soon("the length", [&] { return playing.song->frames() > 0; }); // it looks once more, behind that
        CHECK_SAME(playing.opened.load(), 3);
    }
    {
        const Case at("the sound runs out");
        Playing playing(file, 100);
        const int64_t full = playing.held();
        CHECK(full > 3 * 44100);
        std::vector<double> frames(size_t(4096) * 2);
        for (int64_t taken = 0; taken < full - 44100;)
            taken += playing.deck->mix(frames.data(), 4096);
        soon("more of the song", [&] { return playing.held() >= full - 4096; });
        soon("rest", [&] { return playing.deck->quiet(); });
        CHECK_SAME(playing.opened.load(), 2); // what takes too long is not begun again
        CHECK(playing.song->after(0) != 0);   // nobody knows anything of that part, so nothing is said against it
        CHECK(!playing.song->trouble().failed());
        CHECK_SAME(playing.song->frames(), int64_t(-1));
    }
    {
        const Case at("the end");
        Playing playing(file, 100);
        playing.deck->retire();
        soon("the end", [&] { return playing.deck->gone(); });
    }
}

TEST(a_look_at_the_next_part_without_memory_says_nothing_against_it)
{
    const Bytes file = joined({ silentMp3(400, false), silentMp3(200, true) });
    int opened = 0;
    Song song(1, [&](Reason &) -> std::unique_ptr<Reader> {
        if (++opened == 2)
            throw std::bad_alloc();
        return std::make_unique<MemoryReader>(file);
    });
    Reason reason;
    const auto track = song.open(0, { kNoStop }, reason);
    CHECK(track != nullptr);
    song.learn(0, *track);
    CHECK(song.after(0) != 0);
    bool threw = false;
    try {
        song.explore(kNoStop);
    } catch (const std::bad_alloc &) {
        threw = true;
    }
    CHECK(threw && song.after(0) != 0 && !song.trouble().failed());
    CHECK(song.explore(kNoStop)); // and it can be done again
    CHECK(song.frames() > 0);
}

TEST(an_mp4_has_no_more_packets_than_it_has_bytes)
{
    Packed packed;
    packed.config = Writer().be(4096, 4).be(0, 1).be(16, 1).be(40, 1).be(10, 1).be(14, 1).be(2, 1).be(255, 2).be(0, 8).be(48000, 4).data;
    packed.packets = { Bytes(20, 0) };
    packed.frames = { 4096 };
    Bytes file = makeMp4(packed, makeLoud(48000, 2, 16, 1));
    const auto write = [&file](const char *kind, size_t behind, uint32_t value) {
        const auto found = std::search(file.begin(), file.end(), kind, kind + 4);
        CHECK(found != file.end());
        for (size_t i = 0; i < 4; ++i)
            *(found + ptrdiff_t(4 + behind + i)) = uint8_t(value >> (24 - 8 * i));
    };
    constexpr uint32_t kMany = 1u << 23;
    write("stsz", 4, 1), write("stsz", 8, kMany); // so many packets of one byte each
    write("stts", 8, kMany), write("stsc", 12, kMany);
    watch::largest = 0;
    Reason reason;
    if (const auto track = openTrack(file, reason))
        readOn(*track, 7, 48000);
    const Case at("a file of " + std::to_string(file.size()) + " bytes, " + std::to_string(watch::largest) + " bytes at once");
    CHECK(watch::largest < 40 * file.size() + 4 * 1024 * 1024);
    CHECK(watch::largest > 0 || effort() > 100); // the memory-checked build has its own memory functions
}

TEST(vorbis_books_are_counted_before_anybody_takes_memory_for_them)
{
    // Every way a book can be written, one behind the other. The last one is found only if all of them were read rightly.
    LowBits bits;
    bits.add(5, 8);
    const auto head = [&bits](uint32_t dimensions, uint32_t words) { bits.add(0x564342, 24).add(dimensions, 16).add(words, 24); };
    head(1, 5), bits.add(0, 1).add(0, 1); // the length of each word
    for (uint32_t i = 0; i < 5; ++i)
        bits.add(i, 5);
    bits.add(0, 4);
    head(1, 9), bits.add(0, 1).add(1, 1); // and whether it is there at all
    for (uint32_t i = 0; i < 9; ++i)
        i % 3 ? bits.add(1, 1).add(4, 5) : bits.add(0, 1);
    bits.add(0, 4);
    head(1, 13), bits.add(1, 1).add(2, 5).add(3, 4).add(6, 4).add(4, 3).add(0, 4); // how many there are of each length: 3, 6, 4
    const auto values = [&bits](uint32_t kind, uint32_t width, uint32_t count) {
        bits.add(kind, 4).add(0x1234567890ABCDEF, 64).add(width - 1, 4).add(1, 1);
        for (uint32_t i = 0; i < count; ++i)
            bits.add(i, width);
    };
    head(3, 30), bits.add(1, 1).add(4, 5).add(30, 5), values(1, 7, 3); // a grid: 3 * 3 * 3 is no more than 30
    head(4, 6), bits.add(1, 1).add(2, 5).add(6, 3), values(2, 11, 24); // each word's own values
    head(1, 1000), bits.add(1, 1).add(9, 5).add(1000, 10).add(0, 4);
    const Bytes good = Writer().text("\x05vorbis").bytes(bits.data).data;
    CHECK_SAME(vorbisWords(good.data(), good.size()), uint64_t(5 + 9 + 13 + 30 + 6 + 1000));
    for (size_t n = 0; n < good.size(); ++n) // it reads nothing behind the end
        CHECK(vorbisWords(Bytes(good.begin(), good.begin() + ptrdiff_t(n)).data(), n) <= 5 + 9 + 13 + 30 + 6 + 1000);

    const Bytes greedy = greedyBooks(256);
    CHECK(greedy.size() < 4000);
    CHECK_SAME(vorbisWords(greedy.data(), greedy.size()), uint64_t(256) * ((1u << 23) - 1));
}

TEST(vorbis_with_far_too_many_words_is_refused)
{
    const auto codec = makeCodec(CodecId::Vorbis);
    CHECK(codec != nullptr);
    Contents contents;
    contents.setup = Writer().text("\x01vorbis").le(0, 4).le(2, 1).le(44100, 4).le(0, 12).le(0xB8, 1).le(1, 1).bytes(greedyBooks(2)).data;
    const Reason reason = codec->open(contents);
    CHECK_SAME(int(reason.fault), int(Fault::Unsupported)); // the library itself would call it damaged, once it had the memory
}
