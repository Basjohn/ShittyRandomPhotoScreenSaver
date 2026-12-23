// Monkey's Audio's own SDK, in the tests only: the one encoder of the format there is, and a second opinion on files that
// the tests' own encoder made. Nothing of it is in the product.
#include "ape.h"

// Behind our own headers: they bring Windows' names along.
#include <All.h>
#include <IAPEIO.h>
#include <MACLib.h>

namespace test {

namespace {

class MemoryFile final : public APE::IAPEIO {
public:
    Bytes bytes;

    int Open(const APE::str_utfn *, bool) override { return 0; }
    int Close() override { return 0; }
    int Create(const APE::str_utfn *) override { return 0; }
    int Delete() override { return 0; }
    int Read(void *to, APE::int64 wanted, APE::int64 *got) override
    {
        const size_t n = std::min(size_t(wanted), bytes.size() - at_);
        if (n > 0)
            std::memcpy(to, bytes.data() + at_, n);
        at_ += n;
        if (got)
            *got = APE::int64(n);
        return 0;
    }
    int Write(const void *from, APE::int64 count, APE::int64 *written) override
    {
        const auto n = size_t(count);
        bytes.resize(std::max(bytes.size(), at_ + n));
        if (n > 0)
            std::memcpy(bytes.data() + at_, from, n);
        at_ += n;
        if (written)
            *written = count;
        return 0;
    }
    int Seek(APE::int64 place, APE::SeekMethod from) override
    {
        place += from == APE::SeekFileBegin ? 0 : APE::int64(from == APE::SeekFileCurrent ? at_ : bytes.size());
        if (place < 0 || place > APE::int64(bytes.size()))
            return -1;
        at_ = size_t(place);
        return 0;
    }
    int SetEOF() override
    {
        bytes.resize(at_);
        return 0;
    }
    unsigned char *GetBuffer(int *) override { return nullptr; }
    APE::int64 GetPosition() override { return APE::int64(at_); }
    APE::int64 GetSize() override { return APE::int64(bytes.size()); }

private:
    size_t at_ = 0;
};

} // namespace

Bytes sdkPack(const ApeSource &source, int level, const Bytes &head, const Bytes &tail)
{
    MemoryFile file;
    int problem = 0;
    const std::unique_ptr<APE::IAPECompress> encoder(CreateIAPECompress(&problem));
    CHECK(encoder && problem == 0);
    APE::WAVEFORMATEX format;
    format.wFormatTag = source.isFloat ? WAVE_FORMAT_IEEE_FLOAT : WAVE_FORMAT_PCM;
    format.nChannels = uint16_t(source.channels);
    format.nSamplesPerSec = source.rate;
    format.nBlockAlign = uint16_t(source.frameBytes());
    format.nAvgBytesPerSec = source.rate * source.frameBytes();
    format.wBitsPerSample = uint16_t(source.bits);
    CHECK_SAME(encoder->StartEx(&file, &format, source.isFloat, APE::int64(source.raw.size()), level, head.empty() ? nullptr : head.data(),
                                head.empty() ? -1 : APE::int64(head.size())), 0);
    Bytes raw = source.raw, behind = tail; // it wants to be allowed to write there
    CHECK_SAME(int64_t(encoder->AddData(raw.data(), APE::int64(raw.size()))), int64_t(0));
    CHECK_SAME(int64_t(encoder->Finish(behind.empty() ? nullptr : behind.data(), APE::int64(behind.size()), APE::int64(behind.size()))),
               int64_t(0));
    return file.bytes;
}

bool sdkUnpack(const Bytes &file, Bytes &raw)
{
    MemoryFile source;
    source.bytes = file;
    int problem = 0;
    const std::unique_ptr<APE::IAPEDecompress> decoder(CreateIAPEDecompressEx(&source, &problem));
    if (!decoder || problem != 0)
        return false;
    const auto frames = int64_t(decoder->GetInfo(APE::IAPEInfo::APE_DECOMPRESS_TOTAL_BLOCKS));
    const auto frame = int64_t(decoder->GetInfo(APE::IAPEInfo::APE_INFO_BLOCK_ALIGN));
    raw.resize(size_t(frames * frame));
    for (int64_t at = 0; at < frames;) {
        APE::int64 got = 0;
        if (decoder->GetData(raw.data() + at * frame, APE::int64(frames - at), &got) != 0 || got <= 0)
            return false;
        at += int64_t(got);
    }
    return true;
}

} // namespace test
