// The search that learns: libFuzzer, a part of clang, changes files and goes on from each that reaches code no other one has
// reached. This program is what it asks of each of them (Docs/Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md, "Damaged
// files made by chance"). It runs on GitHub's Linux machines, started by hand (.github/workflows/audio-search.yml), and
// everything in it, the libraries too, is watched by the memory checker and the one for what C++ leaves undefined.
// native/audio/search.py starts it, keeps what it has learnt and sorts what it has found.
#include <sanitizer/allocator_interface.h>
#include <sys/time.h>

#include <csignal>
#include <cstdio>
#include <cstdlib>

#include "../mend.h"
#include "stopped.h"

extern "C" size_t LLVMFuzzerMutate(uint8_t *data, size_t size, size_t most);

namespace {

using namespace test;

constexpr int64_t kMostFrames = 24000, kBehindJump = 5000; // that are played: more than nearly all of the files have
constexpr double kLate = 0.1;                              // seconds in which a stop is heard
constexpr int64_t kMostMemory = 512 * 1024 * 1024;         // bytes at one time, the libraries' too

std::atomic<int64_t> held { 0 }, heldMost { 0 };

void onTaken(const volatile void *, size_t size)
{
    const int64_t now = held.fetch_add(int64_t(size)) + int64_t(size);
    if (now > heldMost.load(std::memory_order_relaxed))
        heldMost.store(now);
}
void onGiven(const volatile void *memory)
{
    held.fetch_sub(int64_t(__sanitizer_get_allocated_size(const_cast<const void *>(memory))));
}

// Whoever does not want the song any more after some time: a clock that counts what this program needs of the processor.
std::atomic<Stop *> stopping { nullptr };
void stopAfter(uint32_t milliseconds)
{
    const itimerval once { {}, { time_t(milliseconds / 1000), suseconds_t(milliseconds % 1000 * 1000) } };
    setitimer(ITIMER_PROF, &once, nullptr);
}

std::string wrongWith(const Input &input)
{
    const int64_t before = held.load();
    heldMost.store(before);
    const Trial trial = endure(std::make_unique<MemoryReader>(input.file), input.places, kMostFrames,
                               { .seconds = 10, .alike = true, .behindJump = kBehindJump });
    if (!trial.wrong.empty())
        return trial.wrong;
    Stop stop;
    stopping.store(&stop);
    stopAfter(input.patience);
    MemoryReader file(input.file);
    const std::string late = stopped(file, input.reads, stop, kLate);
    stopAfter(0);
    stopping.store(nullptr);
    if (!late.empty())
        return late;
    if (const int64_t most = heldMost.load() - before; most > kMostMemory)
        return "it held " + std::to_string(most) + " bytes";
    return {};
}

// Files are mostly packed sound, in which a change reaches nothing new, and what they say of themselves are single numbers
// behind names of four letters, or packets that begin with a full byte. So one such number becomes another one, and more
// often than by chance one that is easily forgotten.
void changeNumber(Bytes &file, Random &random)
{
    const auto isLetter = [](uint8_t c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == ' ' || c == '-'; };
    std::vector<size_t> names;
    for (size_t i = 0, letters = 0; i < file.size(); ++i) {
        letters = isLetter(file[i]) ? letters + 1 : 0;
        if (letters == 4)
            names.push_back(i - 3);
        else if (i > 0 && file[i - 1] == 0xFF && file[i] >= 0xE0)
            names.push_back(i - 1);
    }
    const size_t width = size_t(1) << random.below(4), bits = 8 * width;
    const size_t at = (names.empty() ? 0 : names[size_t(random.below(int64_t(names.size())))]) + size_t(random.below(64));
    if (at + width > file.size())
        return;
    const bool big = random.below(2) != 0;
    uint64_t was = 0;
    for (size_t i = 0; i < width; ++i)
        was |= uint64_t(file[at + i]) << 8 * (big ? width - 1 - i : i);
    const uint64_t full = ~uint64_t(0) >> (64 - bits);
    const uint64_t others[] = { 0, 1, full, full >> 1, (full >> 1) + 1, was + 1, was - 1, was * 2, was / 2, file.size(), file.size() - at, random.next() };
    const uint64_t is = others[random.below(std::size(others))];
    for (size_t i = 0; i < width; ++i)
        file[at + i] = uint8_t(is >> 8 * (big ? width - 1 - i : i));
}

} // namespace

extern "C" int LLVMFuzzerInitialize(int *, char ***)
{
    __sanitizer_install_malloc_and_free_hooks(onTaken, onGiven);
    std::signal(SIGPROF, [](int) {
        if (Stop *stop = stopping.load())
            stop->now();
    });
    return 0;
}

extern "C" int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    if (size < Input::kHead)
        return -1;
    std::string wrong;
    try {
        wrong = wrongWith(Input(data, size));
    } catch (const Failure &failure) {
        wrong = failure.text;
    }
    if (wrong.empty())
        return 0;
    std::fprintf(stderr, "WRONG: %s\n", wrong.c_str());
    std::abort();
}

// libFuzzer's own changes anywhere, or one of a number, or another way to go through the file. Damage behind a checksum would
// end at it, so the sums are mostly made right again, and sometimes left wrong.
extern "C" size_t LLVMFuzzerCustomMutator(uint8_t *data, size_t size, size_t most, unsigned int seed)
{
    Random random(seed);
    const int64_t what = random.below(8);
    if (what < 4 || size <= Input::kHead)
        size = LLVMFuzzerMutate(data, size, most);
    if (size <= Input::kHead)
        return size;
    if (what == 7)
        data[random.below(Input::kHead)] = uint8_t(random.next());
    Bytes file(data + Input::kHead, data + size);
    if (what >= 3 && what < 7)
        changeNumber(file, random);
    if (random.below(8) != 0)
        mend(file);
    std::copy(file.begin(), file.end(), data + Input::kHead);
    return size;
}
