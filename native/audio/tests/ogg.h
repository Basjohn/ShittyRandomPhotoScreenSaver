#pragma once

#include <ogg/ogg.h>

#include <cstring>

#include "support.h"

namespace test {

// Puts packets into Ogg pages with libogg, the format's own library.
class OggWriter {
public:
    explicit OggWriter(int serial) { ogg_stream_init(&stream_, serial); }
    ~OggWriter() { ogg_stream_clear(&stream_); }
    OggWriter(const OggWriter &) = delete;
    OggWriter &operator=(const OggWriter &) = delete;

    void packet(const uint8_t *bytes, size_t n, int64_t granule = 0, bool last = false)
    {
        ogg_packet packet = {};
        packet.packet = const_cast<uint8_t *>(bytes);
        packet.bytes = long(n);
        packet.b_o_s = number_ == 0;
        packet.e_o_s = last;
        packet.granulepos = granule;
        packet.packetno = number_++;
        CHECK_SAME(ogg_stream_packetin(&stream_, &packet), 0);
    }
    void packet(const Bytes &bytes, int64_t granule = 0, bool last = false) { packet(bytes.data(), bytes.size(), granule, last); }

    // Pages as they get full; `all`: now, even if they are not.
    Bytes pages(bool all = false)
    {
        Bytes out;
        ogg_page page;
        while ((all ? ogg_stream_flush(&stream_, &page) : ogg_stream_pageout(&stream_, &page)) != 0) {
            out.insert(out.end(), page.header, page.header + page.header_len);
            out.insert(out.end(), page.body, page.body + page.body_len);
        }
        return out;
    }

private:
    ogg_stream_state stream_ = {};
    int64_t number_ = 0;
};

inline void append(Bytes &to, const Bytes &more) { to.insert(to.end(), more.begin(), more.end()); }

// Where every page of a file begins, and its end.
inline std::vector<size_t> pagesOf(const Bytes &file)
{
    std::vector<size_t> pages { 0 };
    for (size_t at = 0; at < file.size(); pages.push_back(at)) {
        CHECK(at + 27 <= file.size() && std::memcmp(file.data() + at, "OggS", 4) == 0);
        size_t size = 27 + size_t(file[at + 26]);
        for (size_t i = 0; i < file[at + 26]; ++i)
            size += file[at + 27 + i];
        at += size;
    }
    CHECK_SAME(pages.back(), file.size());
    return pages;
}

inline int64_t granuleOf(const Bytes &file, size_t page) { return int64_t(srpss_audio::le64(file.data() + page + 6)); }

// The pages with sound. `delay`: what is not part of it at its beginning.
inline std::vector<Mark> marksOf(const Bytes &file, int64_t delay = 0)
{
    const std::vector<size_t> pages = pagesOf(file);
    std::vector<Mark> marks;
    size_t from = 0;
    int64_t before = 0;
    for (size_t i = 0; i + 1 < pages.size(); ++i) {
        const int64_t granule = granuleOf(file, pages[i]);
        if (granule < 0)
            continue; // its packet ends on a later page
        if (granule > 0) {
            marks.push_back({ from, before - delay });
            before = granule;
        }
        from = pages[i + 1];
    }
    marks.push_back({ file.size(), before - delay });
    return marks;
}

// The most frames that one wrong place in the bytes can cost: two pages, and a little until the codec is back.
inline int64_t mostLost(const std::vector<Mark> &marks)
{
    int64_t longest = 0;
    for (size_t i = 0; i + 1 < marks.size(); ++i)
        longest = std::max(longest, marks[i + 1].frame - marks[i].frame);
    return 2 * longest + 3000;
}

// The last page may hold more than it counts. So once the page before it is gone, nobody knows where its sound begins.
inline void proveGapBeforeTheLast(const Bytes &file, const Bytes &whole, const std::vector<Mark> &marks)
{
    const Mark &lost = marks[marks.size() - 3];
    srpss_audio::Reason reason;
    const auto track = openTrack(destroyed(file, lost.at, lost.at + 8), reason);
    CHECK(track != nullptr);
    const Bytes got = readOn(*track);
    checkBridged(*track, got, whole);
    CHECK(!track->ending().failed());
    CHECK_SAME(got.size(), whole.size());
    CHECK_SAME(track->gaps().size(), size_t(1));
    CHECK(!track->gaps()[0].exact && track->gaps()[0].frame == lost.frame);
}

// Every page that is still one gets the right checksum.
inline void mendPages(Bytes &file)
{
    for (size_t at = 0; at + 27 <= file.size(); ++at) {
        uint8_t *head = file.data() + at;
        if (std::memcmp(head, "OggS", 4) != 0 || at + 27 + head[26] > file.size())
            continue;
        size_t body = 0;
        for (size_t i = 0; i < head[26]; ++i)
            body += head[27 + i];
        if (at + 27 + head[26] + body > file.size())
            continue;
        ogg_page page { head, long(27 + head[26]), head + 27 + head[26], long(body) };
        ogg_page_checksum_set(&page);
    }
}

// The file without its pages [from, to), the numbers of the later ones moved down so that nothing seems to be missing.
inline Bytes withoutPages(const Bytes &file, size_t from, size_t to)
{
    const std::vector<size_t> pages = pagesOf(file);
    Bytes out(file.begin(), file.begin() + ptrdiff_t(pages[from]));
    for (size_t i = to; i + 1 < pages.size(); ++i) {
        Bytes page(file.begin() + ptrdiff_t(pages[i]), file.begin() + ptrdiff_t(pages[i + 1]));
        const auto number = uint32_t(srpss_audio::le32(page.data() + 18) - (to - from));
        for (int k = 0; k < 4; ++k)
            page[size_t(18 + k)] = uint8_t(number >> (8 * k));
        append(out, page);
    }
    mendPages(out);
    return out;
}

inline std::vector<float> floatsOf(const Bytes &bytes)
{
    std::vector<float> out(bytes.size() / sizeof(float));
    if (!out.empty())
        std::memcpy(out.data(), bytes.data(), bytes.size());
    return out;
}

inline Bytes bytesOf(const std::vector<float> &sound)
{
    Bytes out(sound.size() * sizeof(float));
    if (!out.empty())
        std::memcpy(out.data(), sound.data(), out.size());
    return out;
}

// The channels as Vorbis and Opus order them, for each of ours: written down here once more on purpose, from the Vorbis
// specification (4.3.9) and Windows' channel mask.
inline size_t theirs(size_t channels, size_t ours)
{
    static const std::vector<std::vector<size_t>> order {
        {}, { 0 }, { 0, 1 }, { 0, 2, 1 }, { 0, 1, 2, 3 }, { 0, 2, 1, 3, 4 }, { 0, 2, 1, 5, 3, 4 }, { 0, 2, 1, 6, 5, 3, 4 },
        { 0, 2, 1, 7, 5, 6, 3, 4 }
    };
    return order[channels][ours];
}

} // namespace test
