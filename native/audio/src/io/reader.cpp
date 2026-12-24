#include "reader.h"

#include <chrono>
#include <thread>

namespace srpss_audio {

namespace {

// Before each try. Together they are shorter than the sound that is unpacked ahead (deck.cpp), so a drive that is back by
// then is not heard at all.
constexpr std::chrono::milliseconds kPauses[kTries] = { std::chrono::milliseconds(0), std::chrono::milliseconds(1000),
                                                        std::chrono::milliseconds(2500) };
constexpr std::chrono::milliseconds kStep { 10 }; // so soon whoever waits hears that he is stopped

// A search may be given so much, and so many times the length of the file on top.
constexpr uint64_t kLeast = 64 * 1024 * 1024;
constexpr uint64_t kTimes = 32;

} // namespace

Stoppable::Stoppable(std::unique_ptr<Reader> inner, Reading reading)
    : inner_(std::move(inner)), reading_(std::move(reading)), most_(kLeast + kTimes * inner_->size())
{
}

size_t Stoppable::read(uint64_t at, void *to, size_t n)
{
    if (reading_.stop.load() || isSpent())
        return 0;
    struct Told { // whoever waits for the sound
        const std::function<void(bool)> &who;
        bool waits = false;
        void begin()
        {
            if (!waits && who)
                who(waits = true);
        }
        ~Told()
        {
            if (waits)
                who(false);
        }
    } told { reading_.waits };
    auto *out = static_cast<uint8_t *>(to);
    size_t got = inner_->read(at, out, n);
    for (int tries = 0; tries < kTries && inner_->failed() && inner_->canTry(); ++tries) {
        if (kPauses[tries].count() > 0)
            told.begin();
        for (const auto until = std::chrono::steady_clock::now() + kPauses[tries]; std::chrono::steady_clock::now() < until;) {
            if (reading_.stop.load())
                return got;
            std::this_thread::sleep_for(kStep);
        }
        if (!inner_->again())
            break;
        got += inner_->read(at + got, out + got, n - got);
    }
    given_ += got;
    return got;
}

} // namespace srpss_audio
