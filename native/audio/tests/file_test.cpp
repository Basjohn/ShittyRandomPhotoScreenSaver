// The reader of real files, and the count of what the render thread must not do.
#include <cstdio>
#include <filesystem>
#include <fstream>

#include "../src/base/watch.h"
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
    const auto reader = openFile(utf8(file.path), reason);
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
    const auto reader = openFile(utf8(file.path), reason);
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
        const auto reader = openFile(utf8(file.path), reason);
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
        const auto reader = openFile(utf8(file.path), reason);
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

TEST(what_is_no_file_is_refused_with_a_reason)
{
    const std::filesystem::path folder = std::filesystem::path(scratch()) / "a folder.flac";
    std::filesystem::create_directories(folder);
    for (const std::string &path : { utf8(folder), utf8(folder / "nothing here.flac"), std::string(), std::string("a\0b", 3) }) {
        Reason reason;
        CHECK(openFile(path, reason) == nullptr);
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
        auto reader = openFile(utf8(folder / "song.wav"), reason);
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
    const auto reader = openFile(utf8(file.path), reason);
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
