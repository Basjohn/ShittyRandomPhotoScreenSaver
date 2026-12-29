// A file that can be read no further, and a song that nobody wants any more: whatever is being read or looked for ends at
// once then, and nothing untrue is said of the song.
#include <atomic>
#include <thread>

#include "../src/engine/deck.h"
#include "../src/measure.h"
#include "support.h"

using namespace srpss_audio;
using namespace test;

namespace {

constexpr int64_t kSecond = 48000;

// The disk a file is on. From one byte on it gives nothing any more, and it counts who asks all the same.
struct Disk {
    uint64_t lost = UINT64_MAX;
    int asked = 0;
    int spared = 0; // so many reads beyond that byte go well before
};

class LostReader final : public Reader {
public:
    LostReader(Bytes data, Disk &disk) : inner_(std::move(data)), disk_(disk) { }
    uint64_t size() const override { return inner_.size(); }
    bool failed() const override { return failed_; }
    size_t read(uint64_t at, void *to, size_t n) override
    {
        if (at >= size() || n == 0)
            return 0;
        n = size_t(std::min<uint64_t>(n, size() - at));
        if (at + n <= disk_.lost)
            return inner_.read(at, to, n);
        if (!failed_ && disk_.spared > 0) {
            --disk_.spared;
            return inner_.read(at, to, n);
        }
        failed_ = true;
        ++disk_.asked;
        return at < disk_.lost ? inner_.read(at, to, size_t(disk_.lost - at)) : 0;
    }

private:
    MemoryReader inner_;
    Disk &disk_;
    bool failed_ = false;
};

// An MP3 of silence, without its encoder's notes: how long it is shows only when all its frames are counted.
Bytes plainMp3(size_t frames)
{
    constexpr size_t kFrame = 417; // of 128 kbit/s at 44.1 kHz
    Bytes file(frames * kFrame, 0);
    for (size_t at = 0; at < file.size(); at += kFrame)
        file[at] = 0xFF, file[at + 1] = 0xFB, file[at + 2] = 0x90;
    return file;
}

// What a test and the reader of its file tell each other.
struct Talk {
    std::atomic<bool> there { false }; // the reader is at the last piece it gives, and waits
    std::atomic<bool> go { false };    // here it is
    std::atomic<int> late { 0 };       // pieces that were wanted behind that one
};

void waitFor(const std::atomic<bool> &moment)
{
    while (!moment.load())
        std::this_thread::yield();
}

// A file that one can look through for ever: a few frames of an MP3, and behind them nothing but zeros.
class EndlessReader final : public Reader {
public:
    explicit EndlessReader(std::shared_ptr<Talk> talk) : begins_(plainMp3(10)), talk_(std::move(talk)) { }
    uint64_t size() const override { return uint64_t(1) << 40; }
    bool failed() const override { return reads_ > kReads; }
    size_t read(uint64_t at, void *to, size_t n) override
    {
        if (at >= size())
            return 0;
        if (++reads_ > kReads) {
            ++talk_->late;
            return 0;
        }
        if (reads_ == kReads) {
            talk_->there.store(true);
            waitFor(talk_->go);
        }
        n = size_t(std::min<uint64_t>(n, size() - at));
        std::memset(to, 0, n);
        if (at < begins_.size())
            std::memcpy(to, begins_.data() + size_t(at), std::min(n, begins_.size() - size_t(at)));
        return n;
    }

private:
    static constexpr int kReads = 20;
    const Bytes begins_;
    const std::shared_ptr<Talk> talk_;
    int reads_ = 0;
};

} // namespace

TEST(a_file_that_can_be_read_no_further_ends_its_song_and_says_so_in_every_format)
{
    for (const FileKind &kind : fileKinds()) {
        // The AAC is made by a slow and exact encoder of the tests' own, and need not be as long.
        const Sound sound = makeLoud(48000, 2, 16, kind.name == "AAC" ? 60000 : 8 * kSecond);
        const Bytes file = kind.make(sound, {}), whole = unpacked(file);
        for (const double part : { 0.0, 0.3, 0.6, 0.95 })
            for (const bool open : { false, true }) { // the disk goes away before the file is opened, or after that
                const auto lost = uint64_t(double(file.size()) * part);
                const Case at(kind.name + " of " + std::to_string(file.size()) + " bytes, from byte " + std::to_string(lost)
                              + (open ? " on once it is open" : " on"));
                Disk disk;
                if (!open)
                    disk.lost = lost;
                Reason reason;
                const auto track = Track::open(std::make_unique<LostReader>(file, disk), reason);
                disk.lost = lost;
                if (!track) {
                    CHECK(!open);
                    CHECK_SAME(int(reason.fault), int(Fault::CannotRead));
                } else {
                    const Bytes got = readOn(*track);
                    if (file.size() > 65536 || got != whole) { // else what was looked at first was all of it
                        CHECK_SAME(int(track->ending().fault), int(Fault::CannotRead));
                        CHECK(got.size() < whole.size());
                    }
                    if (kind.exact)
                        checkBridged(*track, got, whole);
                }
                const Case tries("asked " + std::to_string(disk.asked) + " times");
                CHECK(disk.asked < 500); // and not once for every byte that is left
            }
    }
}

// A jump reads in several places, and in some of them twice. It is the same when somebody stops the song.
TEST(a_jump_ends_in_words_at_whichever_of_its_reads_the_file_goes_away)
{
    constexpr int64_t kHeard = 5000;
    for (const FileKind &kind : fileKinds()) {
        const Bytes file = kind.make(makeLoud(48000, 2, 16, kind.name == "AAC" ? 60000 : 4 * kSecond), {});
        bool whole = false;
        for (int spared = 0; !whole; ++spared) {
            const Case at(kind.name + ", after " + std::to_string(spared) + " reads");
            CHECK(spared < 1000);
            Disk disk;
            Reason reason;
            const auto track = Track::open(std::make_unique<LostReader>(file, disk), reason);
            CHECK(track != nullptr);
            disk.lost = 0, disk.spared = spared;
            track->seek(track->frames() * 3 / 4);
            const bool isAll = readOn(*track, 7, kHeard).size() == size_t(kHeard) * track->format().frameBytes();
            whole = disk.asked == 0;
            CHECK(isAll || !whole);
            CHECK(isAll || track->ending().fault == Fault::CannotRead);
        }
    }
}

TEST(the_frames_of_a_file_are_not_looked_for_where_it_cannot_be_read)
{
    const Bytes file = plainMp3(1000);
    Reason reason;
    CHECK(openTrack(file, reason) != nullptr);
    for (const size_t lost : { size_t(50000), size_t(200 * 417), file.size() - 200 }) {
        const Case at("from byte " + std::to_string(lost) + " on");
        Disk disk { lost, 0 };
        CHECK(Track::open(std::make_unique<LostReader>(file, disk), reason) == nullptr);
        CHECK_SAME(int(reason.fault), int(Fault::CannotRead));
        const Case tries("asked " + std::to_string(disk.asked) + " times");
        CHECK(disk.asked < 100);
    }
}

TEST(a_song_nobody_wants_any_more_ends_in_the_middle_of_a_search)
{
    const auto talk = std::make_shared<Talk>();
    const auto open = [talk](const std::atomic<bool> &, Reason &) { return std::make_unique<EndlessReader>(talk); };
    Bell mixer, control;
    Deck deck(std::make_shared<Song>(uint64_t(1), open), 0, mixer, control);
    waitFor(talk->there);
    deck.retire();
    talk->go.store(true);
    while (!deck.gone())
        std::this_thread::yield();
    CHECK_SAME(talk->late.load(), 0);
    CHECK(deck.stage() == Deck::Stage::Opening); // what came of it is told to nobody
}

TEST(a_measurement_can_be_stopped_in_the_middle_of_a_search)
{
    const auto talk = std::make_shared<Talk>();
    std::atomic<bool> stop { false };
    std::thread somebody([&talk, &stop] {
        waitFor(talk->there);
        stop.store(true);
        talk->go.store(true);
    });
    EndlessReader reader(talk);
    const bool found = measure(reader, 100, stop).has_value();
    somebody.join();
    CHECK(!found);
    CHECK_SAME(talk->late.load(), 0);
}

TEST(a_track_that_ends_while_it_looks_at_a_further_part_does_not_take_it_from_the_song)
{
    const Sound first = makeLoud(48000, 2, 16, 10 * 4096), second = makeLoud(48000, 1, 16, 5 * 4096, 2);
    const Bytes file = makeChangingFlac({ first, second });
    const auto talk = std::make_shared<Talk>();
    const auto opened = std::make_shared<std::atomic<int>>(0);
    const Opener open = [file, talk, opened](const std::atomic<bool> &, Reason &) -> std::unique_ptr<Reader> {
        if (++*opened == 2) { // to look at the second part
            talk->there.store(true);
            waitFor(talk->go);
        }
        return std::make_unique<MemoryReader>(file);
    };
    const auto song = std::make_shared<Song>(uint64_t(1), open);
    Bell mixer, control;
    {
        Deck deck(song, 0, mixer, control);
        waitFor(talk->there);
        deck.retire();
        talk->go.store(true);
    }
    CHECK(song->after(0) != 0);
    CHECK(!song->trouble().failed());
    // Whoever plays the song next finds out what it is.
    Deck deck(song, 0, mixer, control);
    while (!deck.quiet())
        std::this_thread::yield();
    CHECK_SAME(song->frames(), first.frames() + second.frames());
}
