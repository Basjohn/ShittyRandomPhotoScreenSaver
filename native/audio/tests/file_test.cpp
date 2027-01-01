// The reader of real files, a drive that never answers, and the count of what the render thread must not do.
#include <chrono>
#include <cstdio>
#include <exception>
#include <new>
#include <filesystem>
#include <fstream>
#include <thread>

#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#else
#include <unistd.h>
#endif

#include "../src/base/watch.h"
#include "../src/engine/deck.h"
#include "../src/io/drive.h"
#include "../src/io/file_thread.h"
#include "../src/measure.h"
#include "support.h"

using namespace srpss_audio;
using namespace test;

namespace {

std::string utf8(const std::filesystem::path &path)
{
    const std::u8string text = path.u8string();
    return std::string(text.begin(), text.end());
}

// A file that is there as long as the test.
struct RealFile {
    std::filesystem::path path;

    RealFile(const std::filesystem::path &name, const Bytes &data) : path(std::filesystem::path(scratch()) / name) { write(data); }
    ~RealFile()
    {
        std::error_code ignored;
        std::filesystem::remove(path, ignored);
    }
    // From now on this is all that is in it.
    void write(const Bytes &data) const
    {
        std::ofstream(path, std::ios::binary).write(reinterpret_cast<const char *>(data.data()), std::streamsize(data.size()));
        CHECK(std::filesystem::file_size(path) == data.size());
    }
};

// A drive that is gone. In its place stands a pipe into which nobody writes, so whoever asks it hangs in the system itself. Linux
// ends that for nobody. Windows does when it is told to, but not in every driver: `isDeaf` is one that hears nothing.
class DeadDrive {
public:
    explicit DeadDrive(bool isDeaf = false) : isDeaf_(isDeaf)
    {
#ifdef _WIN32
        CHECK(_pipe(ends_, 256, _O_BINARY) == 0);
#else
        CHECK(pipe(ends_) == 0);
#endif
    }
    ~DeadDrive()
    {
        comeBack();
        close(ends_[0]);
    }
    void ask()
    {
        ++asked;
        while (isDeaf_ && !isBack())
            std::this_thread::sleep_for(std::chrono::milliseconds(1));
        char byte = 0;
#ifdef _WIN32
        (void)_read(ends_[0], &byte, 1);
#else
        [[maybe_unused]] const ssize_t got = read(ends_[0], &byte, 1);
#endif
        ++answered;
    }
    void comeBack() // and every question ends
    {
        if (!isBack_.exchange(true))
            close(ends_[1]);
    }
    bool isBack() const { return isBack_.load(); }
    bool isDeaf() const { return isDeaf_; }

    std::atomic<int> asked { 0 }, answered { 0 }, closed { 0 }; // the last: files that are given back

private:
    static void close(int end)
    {
#ifdef _WIN32
        _close(end);
#else
        ::close(end);
#endif
    }

    const bool isDeaf_;
    int ends_[2] = {};
    std::atomic<bool> isBack_ { false };
};

enum class Hangs { Opening, Reading, Closing };

// A file on such a drive. Before its drive goes it still gives one piece. Once the drive is back it answers after all, as a real one
// does: whoever has asked may be long gone.
class DeadFile final : public SystemFile {
public:
    DeadFile(std::shared_ptr<DeadDrive> drive, Bytes data, Hangs at) : drive_(std::move(drive)), data_(std::move(data)), at_(at) { }
    ~DeadFile() override
    {
        isAnswered(Hangs::Closing);
        ++drive_->closed;
    }
    bool open(const std::string &) override { return isAnswered(Hangs::Opening); }
    uint64_t size() const override { return data_.size(); }
    bool renew(const std::string &) override { return true; }
    bool read(uint64_t at, uint8_t *to, size_t n) override
    {
        if (at > 0 && !isAnswered(Hangs::Reading))
            return false;
        std::copy_n(data_.begin() + ptrdiff_t(at), n, to);
        return true;
    }

private:
    bool isAnswered(Hangs at) const
    {
        if (at != at_)
            return true;
        drive_->ask();
        return drive_->isBack(); // or Windows has ended it
    }

    const std::shared_ptr<DeadDrive> drive_;
    const Bytes data_;
    const Hangs at_;
};

using Clock = std::chrono::steady_clock;

template <typename Moment>
bool waitFor(const Moment &moment) // but not for ever
{
    const auto until = Clock::now() + std::chrono::seconds(5);
    while (!moment() && Clock::now() < until)
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    return moment();
}

// Runs `what`, which will hang in the drive. As soon as it does, `stop` is set, and it has to be over well within a second. The
// drive comes back after five, so that this fails and does not hang itself. What the drive gives then goes to nobody.
template <typename What>
void provesSoonOver(const std::shared_ptr<DeadDrive> &drive, std::atomic<bool> &stop, const What &what)
{
    std::atomic<bool> isOver { false };
    Clock::time_point begins;
    std::thread somebody([&] {
        waitFor([&] { return drive->asked.load() > 0; });
        begins = Clock::now();
        stop.store(true);
        waitFor([&] { return isOver.load(); });
        if (!isOver.load())
            drive->comeBack();
    });
    std::exception_ptr wrong;
    try {
        what();
    } catch (...) { // the thread has to be over first
        wrong = std::current_exception();
    }
    const auto ends = Clock::now();
    isOver.store(true);
    somebody.join();
    if (wrong)
        std::rethrow_exception(wrong);
    const Case at("over after " + std::to_string(std::chrono::duration_cast<std::chrono::milliseconds>(ends - begins).count()) + " ms");
    CHECK_SAME(drive->asked.load(), 1);
    CHECK(ends - begins < std::chrono::milliseconds(900));
#ifdef _WIN32
    CHECK(drive->isDeaf() || waitFor([&] { return drive->answered.load() == 1; })); // the system was told to end it
#endif
    // Whoever takes memory now may get what the reader has given back.
    const std::vector<Bytes> others(40, Bytes(256 * 1024, 0xA5));
    drive->comeBack();
    CHECK(waitFor([&] { return drive->closed.load() == 1; })); // the thread that was left behind ends
    for (const Bytes &one : others)
        CHECK(one == others[0] && one[0] == 0xA5);
}

Bytes noise(size_t n)
{
    Random random(n);
    Bytes data(n);
    for (uint8_t &byte : data)
        byte = uint8_t(random.next());
    return data;
}

} // namespace

TEST(a_real_file_is_read_exactly_from_anywhere)
{
    const Bytes data = noise(3 * 1024 * 1024 + 77);
    const RealFile file(std::filesystem::path(u8"Bj\u00F6rk \u2013 \u97F3\u697D.bin"), data);
    Reason reason;
    const auto reader = openFile(utf8(file.path), kNoStop, reason);
    CHECK(reader != nullptr);
    CHECK_SAME(reader->size(), uint64_t(data.size()));
    Random random(1);
    Bytes part;
    for (int i = 0; i < 400; ++i) {
        const int64_t at = random.below(int64_t(data.size()) + 100), n = random.below(i % 10 ? 5000 : 700000);
        part.assign(size_t(n), 0);
        const size_t got = reader->read(uint64_t(at), part.data(), size_t(n));
        CHECK_SAME(int64_t(got), std::clamp<int64_t>(int64_t(data.size()) - at, 0, n));
        CHECK(std::equal(part.begin(), part.begin() + ptrdiff_t(got), data.begin() + std::min<int64_t>(at, int64_t(data.size()))));
    }
    CHECK(!reader->failed());
}

TEST(a_file_once_read_ahead_needs_no_disk_and_may_be_deleted)
{
    const Bytes data = noise(5 * 1024 * 1024 + 1);
    const RealFile file("ahead.bin", data);
    Reason reason;
    const auto reader = openFile(utf8(file.path), kNoStop, reason);
    CHECK(reader != nullptr);
    int pieces = 0;
    while (reader->readAhead())
        ++pieces;
    CHECK_SAME(pieces, 21); // of 256 KB
    CHECK(!reader->readAhead());
    CHECK(std::filesystem::remove(file.path)); // nobody is kept from it while it plays
    Bytes all(data.size());
    CHECK_SAME(reader->read(0, all.data(), all.size()), all.size());
    CHECK(all == data);
}

TEST(what_cannot_be_read_ahead_is_tried_when_it_is_wanted_and_then_not_before_somebody_says_so)
{
    constexpr size_t kPiece = 256 * 1024;
    const Bytes data = noise(8 * kPiece), begins(data.begin(), data.begin() + ptrdiff_t(2 * kPiece));
    for (const bool back : { false, true }) {
        const Case at(back ? "the disk is there again in time" : "the disk is gone");
        const RealFile file("breaks off.bin", data);
        Reason reason;
        const auto reader = openFile(utf8(file.path), kNoStop, reason);
        CHECK(reader != nullptr);
        CHECK(reader->readAhead());
        CHECK(reader->readAhead());
        file.write(begins); // the rest cannot be read any more
        CHECK(!reader->readAhead());
        CHECK(!reader->failed()); // nobody has missed anything yet
        if (back)
            file.write(data);
        CHECK(!reader->readAhead()); // it waits until it is wanted

        Bytes got(data.size());
        CHECK_SAME(reader->read(0, got.data(), begins.size()), begins.size());
        CHECK(!reader->failed());
        const size_t all = reader->read(0, got.data(), got.size());
        CHECK_SAME(all, back ? data.size() : begins.size());
        CHECK_SAME(reader->failed(), !back);
        CHECK(std::equal(got.begin(), got.begin() + ptrdiff_t(all), data.begin()));

        file.write(data); // too late: a disk that was gone when it was needed is asked for nothing more of itself
        CHECK_SAME(reader->read(0, got.data(), got.size()), all);
        CHECK(!reader->readAhead());
    }
}

TEST(a_file_that_is_there_again_is_read_on_and_another_one_in_its_place_is_not)
{
    constexpr size_t kPiece = 256 * 1024;
    const Bytes data = noise(3 * kPiece);
    enum class Then { Back, Other, Never };
    for (const Then then : { Then::Back, Then::Other, Then::Never }) {
        const Case at(then == Then::Back ? "it is there again" : then == Then::Other ? "another one is there" : "it stays away");
        const RealFile file("away.bin", data), old("away, by the old way.bin", {});
        const auto changed = std::filesystem::last_write_time(file.path);
        // As when a drive is unplugged: there is no file, and the way to the one that was there leads nowhere.
        const auto unplug = [&] {
            std::filesystem::rename(file.path, old.path);
            std::filesystem::resize_file(old.path, 0);
        };
        Reason reason;
        const auto reader = openFile(utf8(file.path), kNoStop, reason);
        CHECK(reader != nullptr);
        Bytes got(data.size());
        const auto piece = [&](size_t i) { return reader->read(i * kPiece, got.data() + i * kPiece, kPiece); };
        CHECK_SAME(piece(0), kPiece);
        unplug();
        CHECK_SAME(piece(1), size_t(0));
        for (int i = 0; i < kTries - (then != Then::Never); ++i) {
            CHECK(reader->failed() && reader->canTry());
            CHECK(reader->again());
            CHECK(!reader->failed());
            CHECK_SAME(piece(1), size_t(0));
        }
        CHECK(reader->failed());
        CHECK_SAME(reader->canTry(), then != Then::Never);
        if (then != Then::Never) {
            file.write(data);
            std::filesystem::last_write_time(file.path, then == Then::Back ? changed : changed + std::chrono::seconds(2));
        }
        CHECK_SAME(reader->again(), then == Then::Back);
        CHECK_SAME(piece(1), then == Then::Back ? kPiece : size_t(0));
        CHECK_SAME(reader->canTry(), then == Then::Back);
        if (then != Then::Back)
            continue;
        CHECK(!reader->failed());
        unplug(); // once more, and there are as many tries as before
        for (int i = 0; i < kTries; ++i) {
            CHECK_SAME(piece(2), size_t(0));
            CHECK(reader->again());
        }
        CHECK_SAME(piece(2), size_t(0));
        CHECK(!reader->again());
        CHECK_SAME(piece(1), kPiece); // what is in memory is still there
        CHECK(std::equal(got.begin(), got.begin() + ptrdiff_t(2 * kPiece), data.begin()));
    }
}

TEST(whoever_stops_does_not_wait_for_a_drive_that_never_answers)
{
    const Bytes data = makeWav(makeSound(44100, 2, 16, 200000)); // four pieces
    for (const bool isDeaf : { false, true })
        for (const Hangs hangs : { Hangs::Opening, Hangs::Reading, Hangs::Closing }) {
            const Case at(std::string(hangs == Hangs::Opening ? "it opens the file" : hangs == Hangs::Reading ? "it reads" : "it closes the file")
                          + (isDeaf ? ", and nobody can end that" : ""));
            const auto drive = std::make_shared<DeadDrive>(isDeaf);
            std::atomic<bool> stop { false }, unheard { false };
            provesSoonOver(drive, hangs == Hangs::Closing ? unheard : stop, [&] { // a file that is closed was played to its end
                Reason reason;
                auto reader = openFile(std::make_unique<DeadFile>(drive, data, hangs), "a song.wav", stop, reason);
                CHECK_SAME(reader == nullptr, hangs == Hangs::Opening);
                if (!reader) {
                    CHECK_SAME(int(reason.fault), int(Fault::Stopped));
                    return;
                }
                const auto track = Track::open(std::make_unique<Stoppable>(std::move(reader), Reading { stop }), reason);
                CHECK(track != nullptr);
                const Bytes got = readOn(*track);
                if (hangs == Hangs::Reading) {
                    CHECK(!got.empty() && got.size() < data.size() / 2);
                    CHECK_SAME(int(track->ending().fault), int(Fault::Stopped)); // the file is not damaged
                }
            });
        }
}

TEST(a_drive_that_stays_away_keeps_a_handful_of_threads_and_then_its_files_say_so_at_once_and_no_others)
{
    const RealFile real("on a good drive.bin", noise(1000));
    const std::string good = utf8(std::filesystem::absolute(real.path)), gone = "a song.wav"; // without a drive in its name
    const auto drive = std::make_shared<DeadDrive>(true);
    const auto open = [&](Hangs hangs, Reason &reason) {
        return openFile(std::make_unique<DeadFile>(drive, Bytes(1000, 1), hangs), gone, kNoStop, reason);
    };
    const auto known = FileDrive::of(gone); // somebody has another file on it: its count outlives the threads
    CHECK(FileDrive::of(good) != known);
    for (int i = 0; i < FileDrive::kMostLeft; ++i) {
        const Case at("file " + std::to_string(i));
        Reason reason;
        CHECK(open(Hangs::Closing, reason) != nullptr); // and it is let go of
    }
    CHECK_SAME(drive->asked.load(), FileDrive::kMostLeft);
    Reason reason;
    CHECK(open(Hangs::Reading, reason) == nullptr);
    CHECK(reason.fault == Fault::CannotRead && !reason.text.empty());
    CHECK_SAME(drive->asked.load(), FileDrive::kMostLeft); // nobody has asked it for that
    for (int i = 0; i < 2 * FileDrive::kMostLeft; ++i)
        CHECK(openFile(good, kNoStop, reason) != nullptr); // on a drive that answers, as often as anybody likes
    drive->comeBack();
    CHECK(waitFor([&] { return open(Hangs::Opening, reason) != nullptr; }));
    CHECK(waitFor([&] { return known->left.load() == 0; }));
}

TEST(files_that_fail_together_are_known_by_their_names)
{
    const struct {
        const char *path, *drive;
    } windows[] = {
        { "D:\\Music\\a.flac", "d:" },
        { "d:/Music/a.flac", "d:" },
        { "\\\\?\\D:\\Music\\a.flac", "d:" },
        { "\\\\NAS\\music\\a.flac", "\\\\nas" },
        { "//nas/other/a.flac", "\\\\nas" }, // the computer goes, and all it shares with it
        { "\\\\?\\UNC\\nas\\music\\a.flac", "\\\\nas" },
        { "\\\\other\\music\\a.flac", "\\\\other" },
        { "\\\\nas", "\\\\nas" },
        { "\\\\?\\Volume{12-ab}\\a.flac", "volume{12-ab}" },
        { "a.flac", "" },
        { "", "" },
    };
    for (const auto &one : windows) {
        const Case at(one.path);
        CHECK_SAME(driveOnWindows(one.path), std::string(one.drive));
    }
    const std::string table = "22 28 0:21 / /proc rw - proc proc rw\n"
                              "28 1 8:2 / / rw,relatime shared:1 - ext4 /dev/sda2 rw\n"
                              "31 28 0:40 / /mnt/nas rw - nfs4 nas:/music rw\n"
                              "32 28 8:17 / /media/me/My\\040Disk rw - ext4 /dev/sdb1 rw\n"
                              "33 28 0:50 / /run/user/1000/gvfs rw - fuse.gvfsd-fuse gvfsd-fuse rw\n"
                              "34 31 0:41 / /mnt/nas/deep rw - nfs4 other:/deep rw\n"
                              "a line that says nothing\n";
    const struct {
        const char *path, *drive;
    } linux_[] = {
        { "/home/me/a.flac", "/" },
        { "/mnt/nas/a.flac", "/mnt/nas" },
        { "/mnt/nas", "/mnt/nas" },
        { "/mnt/nas2/a.flac", "/" }, // not within it
        { "/mnt/nas/deep/a.flac", "/mnt/nas/deep" },
        { "/media/me/My Disk/a.flac", "/media/me/My Disk" },
        { "/run/user/1000/gvfs/smb-share:server=nas,share=a/b/c.flac", "/run/user/1000/gvfs/smb-share:server=nas,share=a" },
        { "/run/user/1000/gvfs", "/run/user/1000/gvfs" },
        { "a.flac", "" },
        { "", "" },
    };
    for (const auto &one : linux_) {
        const Case at(one.path);
        CHECK_SAME(driveOnLinux(one.path, table), std::string(one.drive));
        CHECK_SAME(driveOnLinux(one.path, ""), std::string()); // no table: they all share one count
    }
}

TEST(each_drive_is_kept_as_long_as_somebody_knows_it)
{
    const auto one = FileDrive::of("a song.wav"), same_ = FileDrive::of("another.wav");
    CHECK(one == same_);
    one->left = 3;
    CHECK_SAME(FileDrive::of("a third.wav")->left.load(), 3);
    one->left = 0;
}

TEST(a_question_that_finds_no_memory_is_answered_and_so_is_the_next_one)
{
    FileThread thread(std::make_unique<DeadFile>(std::make_shared<DeadDrive>(), Bytes(1000, 1), Hangs::Reading), FileDrive::of("a song.wav"), kNoStop);
    CHECK(!thread.ask([](SystemFile &) -> bool { throw std::bad_alloc(); }));
    CHECK(thread.ask([](SystemFile &file) { return file.size() == 1000; }));
}

TEST(a_deck_and_a_measurement_end_while_their_drive_never_answers)
{
    const Bytes data = makeWav(makeSound(44100, 2, 16, 200000));
    for (const Hangs hangs : { Hangs::Opening, Hangs::Reading }) {
        const Case at(hangs == Hangs::Opening ? "it opens the file" : "it reads");
        const auto drive = std::make_shared<DeadDrive>(), other = std::make_shared<DeadDrive>();
        const Opener open = [&](const std::atomic<bool> &stop, Reason &reason) {
            return openFile(std::make_unique<DeadFile>(drive, data, hangs), "a song.wav", stop, reason);
        };
        Bell mixer, control;
        auto deck = std::make_unique<Deck>(std::make_shared<Song>(uint64_t(1), open), 0, mixer, control);
        std::atomic<bool> stop { false };
        provesSoonOver(drive, stop, [&] {
            while (!stop.load())
                std::this_thread::yield();
            deck.reset();
        });

        stop.store(false);
        provesSoonOver(other, stop, [&] {
            Reason reason;
            if (const auto reader = openFile(std::make_unique<DeadFile>(other, data, hangs), "a song.wav", stop, reason))
                CHECK(!measure(*reader, 100, stop));
        });
    }
}

TEST(once_it_is_stopped_nothing_is_asked_of_a_file_and_that_is_the_reason)
{
    const auto drive = std::make_shared<DeadDrive>();
    drive->comeBack();
    const std::atomic<bool> stop { true };
    Reason reason;
    CHECK(openFile(std::make_unique<DeadFile>(drive, Bytes(1000, 1), Hangs::Opening), "a song.wav", stop, reason) == nullptr);
    CHECK_SAME(int(reason.fault), int(Fault::Stopped));
    CHECK_SAME(drive->asked.load(), 0);
    const Stoppable stopped(std::make_unique<MemoryReader>(Bytes(1000, 1)), Reading { stop });
    CHECK(stopped.failed());
    CHECK_SAME(int(stopped.trouble().fault), int(Fault::Stopped));
}

TEST(what_is_no_file_is_refused_with_a_reason)
{
    const std::filesystem::path folder = std::filesystem::path(scratch()) / "a folder.flac";
    std::filesystem::create_directories(folder);
    for (const std::string &path : { utf8(folder), utf8(folder / "nothing here.flac"), std::string(), std::string("a\0b", 3) }) {
        Reason reason;
        CHECK(openFile(path, kNoStop, reason) == nullptr);
        CHECK(reason.fault == Fault::CannotRead && !reason.text.empty());
    }
    std::filesystem::remove(folder);

    Bytes wma { 0x30, 0x26, 0xB2, 0x75, 0x8E, 0x66, 0xCF, 0x11, 0xA6, 0xD9, 0x00, 0xAA, 0x00, 0x62, 0xCE, 0x6C };
    wma.resize(9000);
    Reason reason;
    CHECK(openTrack(wma, reason) == nullptr);
    CHECK(reason.fault == Fault::Unsupported && reason.text.find("WMA") != std::string::npos);
}

TEST(a_song_behind_a_very_long_path_plays)
{
    // The test itself goes by Windows' long form. The core gets the plain path, as a playlist has it.
    const auto real = [](std::filesystem::path path) {
#ifdef _WIN32
        return std::filesystem::path(L"\\\\?\\" + path.make_preferred().native());
#else
        return path;
#endif
    };
    const std::filesystem::path top = std::filesystem::absolute(scratch()) / "long";
    std::filesystem::path folder = top;
    std::filesystem::create_directory(real(folder));
    while (utf8(folder).size() < 330)
        std::filesystem::create_directory(real(folder /= "a folder with quite a long name to it"));
    const Sound sound = makeSound(44100, 2, 16, 9000);
    const Bytes data = makeWav(sound);
    std::ofstream(real(folder / "song.wav"), std::ios::binary)
        .write(reinterpret_cast<const char *>(data.data()), std::streamsize(data.size()));
    {
        Reason reason;
        auto reader = openFile(utf8(folder / "song.wav"), kNoStop, reason);
        CHECK(reader != nullptr);
        const auto track = Track::open(std::move(reader), reason);
        CHECK(track != nullptr);
        checkBytes(readOn(*track), sound.stored(), sound.format().frameBytes(), "the song");
    }
    std::filesystem::remove_all(real(top));
}

TEST(the_render_thread_cannot_break_its_rule_unseen)
{
    // Stand in for the render thread and do each of the three things once.
    const Bytes data = noise(1000);
    const RealFile file("watched.bin", data);
    Reason reason;
    const auto reader = openFile(utf8(file.path), kNoStop, reason);
    CHECK(reader != nullptr);
    Mutex mutex;
    uint8_t byte = 0;
    reader->read(0, &byte, 1); // from here on it is in memory: reading it again takes none
    const auto count = [] { return watch::breaches.load(); };

    const uint64_t before = count();
    mutex.lock();
    mutex.unlock();
    CHECK_SAME(count(), before); // any other thread may
    watch::role = watch::Role::Render;
    mutex.lock();
    mutex.unlock();
    const uint64_t locked = count();
    reader->read(0, &byte, 1);
    const uint64_t read = count();
    void *memory = ::operator new(16);
    const uint64_t taken = count();
    ::operator delete(memory);
    const uint64_t given = count();
    watch::role = watch::Role::Other;
    CHECK(locked > before);
    CHECK(read > locked);
    if (effort() <= 100) // the memory-checked build has its own memory functions
        CHECK(taken > read && given > taken);
    watch::breaches.store(before);
}
