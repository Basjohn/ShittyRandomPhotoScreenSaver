#include "file_name.h"

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <string_view>
#include <vector>

namespace srpss_audio {

std::optional<std::u16string> wideName(const std::string &path)
{
    std::u16string wide;
    wide.reserve(path.size());
    for (size_t at = 0; at < path.size();) {
        const auto first = uint32_t(uint8_t(path[at]));
        const size_t n = first < 0x80 ? 1 : first >= 0xC2 && first < 0xE0 ? 2 : first >= 0xE0 && first < 0xF0 ? 3 : first >= 0xF0 && first < 0xF5 ? 4 : 0;
        if (n == 0 || n > path.size() - at)
            return std::nullopt;
        uint32_t letter = n == 1 ? first : first & (0x7Fu >> n);
        for (size_t i = 1; i < n; ++i) {
            const auto next = uint32_t(uint8_t(path[at + i]));
            if ((next & 0xC0) != 0x80)
                return std::nullopt;
            letter = (letter << 6) | (next & 0x3F);
        }
        if ((n == 3 && letter < 0x800) || (n == 4 && (letter < 0x10000 || letter > 0x10FFFF))) // written longer than it has to be
            return std::nullopt;
        if (letter >= 0x10000) {
            wide += char16_t(0xD800 + ((letter - 0x10000) >> 10));
            wide += char16_t(0xDC00 + ((letter - 0x10000) & 0x3FF));
        } else {
            wide += char16_t(letter); // half of a letter, too
        }
        at += n;
    }
    return wide;
}

std::u16string longName(const std::u16string &path, const std::u16string &here)
{
    constexpr std::u16string_view kLong = u"\\\\?\\", kDevice = u"\\\\.\\", kShare = u"\\\\";
    const auto begins = [](const std::u16string &text, std::u16string_view with) { return text.compare(0, with.size(), with) == 0; };
    if (begins(path, kLong) || path.empty())
        return path; // it is taken word by word already
    std::u16string name = path;
    for (char16_t &letter : name)
        if (letter == u'/')
            letter = u'\\';
    if (begins(name, kDevice) || begins(name, kLong))
        return name;
    const auto hasDrive = [](const std::u16string &text) { return text.size() > 1 && text[1] == u':'; };
    const bool isShare = begins(name, kShare);
    if (!isShare && !(hasDrive(name) && name.size() > 2 && name[2] == u'\\')) { // it counts from somewhere
        // "C:song" counts from where the program stands on that drive. Nobody writes that, so it is left to Windows.
        if (hasDrive(name) || here.empty())
            return path;
        std::u16string from = here;
        if (name[0] == u'\\') { // from the root of the drive or of the share it stands on
            const std::u16string whole = longName(here, {});
            const bool isOnShare = begins(whole, u"\\\\?\\UNC\\");
            size_t ends = whole.find(u'\\', kLong.size());
            for (int i = 0; isOnShare && i < 2 && ends != std::u16string::npos; ++i)
                ends = whole.find(u'\\', ends + 1);
            from = whole.substr(0, ends);
        }
        if (begins(from, kLong))
            from = begins(from, u"\\\\?\\UNC\\") ? u"\\\\" + from.substr(8) : from.substr(4);
        return longName(from + u"\\" + name, {});
    }
    std::vector<std::u16string> parts;
    const size_t fixed = isShare ? 2 : 1; // the computer and its share, or the drive: ".." leads no higher
    for (size_t at = isShare ? 2 : 0; at <= name.size();) {
        const size_t ends = std::min(name.find(u'\\', at), name.size());
        std::u16string part = name.substr(at, ends - at);
        at = ends + 1;
        if (part == u"..") {
            if (parts.size() > fixed)
                parts.pop_back();
        } else if (!part.empty() && part != u".") {
            parts.push_back(std::move(part));
        }
    }
    std::u16string whole(isShare ? u"\\\\?\\UNC" : u"\\\\?");
    for (const std::u16string &part : parts)
        whole += u"\\" + part;
    return whole;
}

} // namespace srpss_audio
