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
#include "../src/io/file_name.h"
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

// Names. Windows' own are units of 16 bits and need be no text; the core gets them as Python's os.fsencode writes them.

namespace {

// As os.fsencode does it: half of a letter like any other one.
std::string encoded(const std::u16string &name)
{
    std::string out;
    for (size_t i = 0; i < name.size(); ++i) {
        uint32_t letter = name[i];
        if (letter >= 0xD800 && letter < 0xDC00 && i + 1 < name.size() && name[i + 1] >= 0xDC00 && name[i + 1] < 0xE000)
            letter = 0x10000 + ((letter - 0xD800) << 10) + (uint32_t(name[++i]) - 0xDC00);
        const int more = letter < 0x80 ? 0 : letter < 0x800 ? 1 : letter < 0x10000 ? 2 : 3;
        static constexpr uint32_t kFirst[] = { 0, 0xC0, 0xE0, 0xF0 };
        out += char(kFirst[more] | (letter >> (6 * more)));
        for (int k = more - 1; k >= 0; --k)
            out += char(0x80 | ((letter >> (6 * k)) & 0x3F));
    }
    return out;
}

const std::u16string kNames[] = {
    u"Gr\u00FC\u00DFe \u0141\u00F3d\u017A", u"\u0391\u03B8\u03AE\u03BD\u03B1", u"\u041C\u043E\u0441\u043A\u0432\u0430", u"\u05E9\u05DC\u05D5\u05DD",
    u"\u0645\u0631\u062D\u0628\u0627", u"\u0928\u092E\u0938\u094D\u0924\u0947", u"\u0E2A\u0E27\u0E31\u0E2A\u0E14\u0E35", u"\u10D2\u10D0\u10DB\u10D0",
    u"\u1230\u120B\u121D", u"\uC548\uB155", u"\u3053\u3093\u306B\u3061\u306F", u"\u4F60\u597D", u"\U00020BB7\u91CE\u5BB6", u"\U0001F3B5 \U0001F468\u200D\U0001F469",
    u"caf\u00E9", u"cafe\u0301", // one word, written in two ways: two files
};

} // namespace

TEST(a_name_is_taken_unit_for_unit_and_what_is_none_is_refused)
{
    for (uint32_t unit = 1; unit < 0x10000; ++unit) // each of them alone, halves of letters as well
        CHECK(wideName(encoded(std::u16string(1, char16_t(unit)))) == std::u16string(1, char16_t(unit)));
    for (const std::u16string &name : kNames)
        CHECK(wideName(encoded(name)) == name);
    CHECK(wideName(std::string("a\xED\xA0\x80z")) == std::u16string({ u'a', char16_t(0xD800), u'z' }));
    for (const char *const wrong : { "\xC0\x80", "\xC1\xBF", "\xE0\x80\x80", "\xE0\x9F\xBF", "\xF0\x8F\xBF\xBF", "\xF4\x90\x80\x80", "\xF5\x80\x80\x80",
                                     "a\xC3", "a\xE2\x82", "a\xF0\x9F\x8E", "\x80", "\xC3z", "\xFF" }) {
        const Case at(inQuotes(wrong));
        CHECK(!wideName(wrong));
    }
}

TEST(every_absolute_name_gets_the_long_form_of_the_same_place)
{
    const struct {
        const char16_t *path, *here, *whole;
    } rows[] = {
        { u"C:\\Music\\a.mp3", u"", u"\\\\?\\C:\\Music\\a.mp3" },
        { u"C:/Music//./b/../a.mp3", u"", u"\\\\?\\C:\\Music\\a.mp3" },
        { u"C:\\..\\..\\a.mp3", u"", u"\\\\?\\C:\\a.mp3" }, // a drive has nothing above it
        { u"Z:\\a. \\b.", u"", u"\\\\?\\Z:\\a. \\b." },
        { u"C:\\CON", u"", u"\\\\?\\C:\\CON" },
        { u"\\\\nas\\music\\x\\..\\a.mp3", u"", u"\\\\?\\UNC\\nas\\music\\a.mp3" },
        { u"//nas/music/../../a.mp3", u"", u"\\\\?\\UNC\\nas\\music\\a.mp3" }, // nor has a share
        { u"\\\\?\\C:\\a\\..\\b. ", u"", u"\\\\?\\C:\\a\\..\\b. " },           // word by word already
        { u"\\\\?\\UNC\\nas\\music\\a", u"", u"\\\\?\\UNC\\nas\\music\\a" },
        { u"//?/C:/a", u"", u"\\\\?\\C:\\a" },
        { u"a\\b.mp3", u"C:\\Music", u"\\\\?\\C:\\Music\\a\\b.mp3" },
        { u"..\\b.mp3", u"\\\\nas\\music\\x", u"\\\\?\\UNC\\nas\\music\\b.mp3" },
        { u"b.mp3", u"\\\\?\\C:\\Music", u"\\\\?\\C:\\Music\\b.mp3" },
        { u"\\b.mp3", u"D:\\Music\\x", u"\\\\?\\D:\\b.mp3" },
        { u"/b.mp3", u"\\\\nas\\music\\x", u"\\\\?\\UNC\\nas\\music\\b.mp3" },
        { u"C:b.mp3", u"C:\\Music", u"C:b.mp3" }, // from where the program stands on that drive: Windows knows
        { u"b.mp3", u"", u"b.mp3" },
        { u"", u"C:\\Music", u"" },
    };
    for (const auto &row : rows) {
        const Case at(encoded(row.path));
        CHECK_SAME(encoded(longName(row.path, row.here)), encoded(row.whole));
    }
    const std::u16string far = u"C:\\" + std::u16string(32000, u'x');
    CHECK(longName(far, u"") == u"\\\\?\\" + far);
}

TEST(a_file_of_every_name_opens_and_no_other_in_its_place)
{
    std::vector<std::u16string> names(std::begin(kNames), std::end(kNames));
#ifdef _WIN32
    for (const std::u16string &odd : { std::u16string { u'x', char16_t(0xD83C) }, std::u16string { char16_t(0xDFB5), u'x' },
                                       std::u16string(u"ends with a dot."), std::u16string(u"ends with a space "), std::u16string(u"CON") })
        names.push_back(odd);
#endif
    const std::filesystem::path folder = std::filesystem::absolute(scratch()) / "names";
    std::filesystem::create_directory(folder);
    const auto real = [&](const std::u16string &name) { // not by the core's own way to it
#ifdef _WIN32
        std::filesystem::path top = folder;
        return std::filesystem::path(L"\\\\?\\" + top.make_preferred().native() + L"\\" + std::wstring(name.begin(), name.end()));
#else
        return std::filesystem::path(folder.native() + "/" + encoded(name));
#endif
    };
    const auto dataOf = [](size_t i) { return Bytes(100 + i, uint8_t(i)); };
    for (size_t i = 0; i < names.size(); ++i) {
        const Bytes data = dataOf(i);
        std::ofstream(real(names[i]), std::ios::binary).write(reinterpret_cast<const char *>(data.data()), std::streamsize(data.size()));
    }
    for (size_t i = 0; i < names.size(); ++i) {
        const Case at(inQuotes(encoded(names[i])));
        Reason reason;
        const auto reader = openFile(utf8(folder) + "/" + encoded(names[i]), kNoStop, reason);
        CHECK(reader != nullptr);
        Bytes got(1000);
        got.resize(reader->read(0, got.data(), got.size()));
        CHECK(got == dataOf(i));
    }
    for (const std::u16string &name : names)
        std::filesystem::remove(real(name));
    std::filesystem::remove(folder);
}

// How much of a file is asked for, and that no byte of it is asked for twice.

namespace {

struct Questions {
    std::vector<std::pair<uint64_t, size_t>> asked;
};

// A file that is made up as it is read.
class MadeUp final : public SystemFile {
public:
    MadeUp(uint64_t size, std::shared_ptr<Questions> questions) : size_(size), questions_(std::move(questions)) { }
    static uint8_t at(uint64_t place) { return uint8_t(place * 31 + (place >> 16)); }
    bool open(const std::string &) override { return true; }
    uint64_t size() const override { return size_; }
    bool renew(const std::string &) override { return true; }
    bool read(uint64_t from, uint8_t *to, size_t n) override
    {
        questions_->asked.push_back({ from, n });
        for (size_t i = 0; i < n; ++i)
            to[i] = at(from + i);
        return from + n <= size_;
    }

private:
    const uint64_t size_;
    const std::shared_ptr<Questions> questions_;
};

} // namespace

TEST(a_look_at_a_file_costs_little_and_reading_on_comes_in_long_pieces)
{
    constexpr uint64_t kUnit = 64 * 1024, kSize = 100 * 1024 * 1024 + 1000;
    const auto questions = std::make_shared<Questions>();
    Reason reason;
    const auto reader = openFile(std::make_unique<MadeUp>(kSize, questions), "a song.wav", kNoStop, reason);
    CHECK(reader != nullptr);
    Bytes part(1000);
    CHECK_SAME(reader->read(0, part.data(), 10), size_t(10));
    CHECK_SAME(reader->read(kSize - 128, part.data(), 128), size_t(128));
    CHECK_SAME(reader->taken(), kUnit + 1000); // the tags at its two ends
    for (size_t i = 0; i < 128; ++i)
        CHECK(part[i] == MadeUp::at(kSize - 128 + i));
    questions->asked.clear();
    for (uint64_t at = 0; at < 2 * 1024 * 1024; at += 1000) {
        CHECK_SAME(reader->read(at, part.data(), 1000), size_t(1000));
        CHECK(part[0] == MadeUp::at(at) && part[999] == MadeUp::at(at + 999));
    }
    std::vector<size_t> lengths;
    uint64_t next = kUnit;
    for (const auto &[from, n] : questions->asked) {
        CHECK_SAME(from, next); // one behind the other, and none twice
        next = from + n;
        lengths.push_back(n / kUnit);
    }
    CHECK(lengths.size() == 10 && std::vector<size_t>(lengths.begin(), lengths.begin() + 4) == std::vector<size_t>({ 1, 2, 4, 4 }));

    // What is there already is not asked for again, and what was not used for the longest time goes when 64 MB are full.
    for (uint64_t at = 0; at < 90 * 1024 * 1024; at += kUnit)
        reader->read(at, part.data(), 1);
    const uint64_t before = reader->taken();
    CHECK(before <= 90 * 1024 * 1024 + 5 * kUnit);
    reader->read(89 * 1024 * 1024, part.data(), 1);
    CHECK_SAME(reader->taken(), before);
    reader->read(0, part.data(), 1);
    CHECK_SAME(reader->taken(), before + kUnit);

    // Who reads on comes to a piece that is there already: the longer piece ends before it.
    const auto other = openFile(std::make_unique<MadeUp>(kSize, questions), "another song.wav", kNoStop, reason);
    CHECK(other != nullptr);
    other->read(6 * kUnit, part.data(), 1);
    questions->asked.clear();
    for (uint64_t at = 0; at < 12 * kUnit; at += kUnit)
        other->read(at, part.data(), 1);
    std::vector<bool> came(64);
    came[6] = true;
    for (const auto &[from, n] : questions->asked)
        for (uint64_t unit = from / kUnit; unit < (from + n) / kUnit; ++unit) {
            CHECK(unit < came.size() && !came[unit]);
            came[unit] = true;
        }
}
