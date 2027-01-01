#include "drive.h"

#include <algorithm>
#include <map>
#include <mutex>
#include <string_view>

#include "../base/watch.h"

#ifndef _WIN32
#include <fcntl.h>
#include <unistd.h>
#endif

namespace srpss_audio {

namespace {

char lower(char c) { return c >= 'A' && c <= 'Z' ? char(c - 'A' + 'a') : c; }

// The table writes a space, a tab, a line's end and a backslash as \ and three digits to the base of 8.
std::string plain(std::string_view word)
{
    std::string text;
    for (size_t i = 0; i < word.size(); ++i) {
        const auto digit = [&](size_t at) { return at < word.size() && word[at] >= '0' && word[at] <= '7' ? word[at] - '0' : -1; };
        if (word[i] == '\\' && digit(i + 1) >= 0 && digit(i + 2) >= 0 && digit(i + 3) >= 0) {
            text += char(digit(i + 1) * 64 + digit(i + 2) * 8 + digit(i + 3));
            i += 3;
        } else {
            text += word[i];
        }
    }
    return text;
}

#ifndef _WIN32
// The system makes it up when it is read, and asks no drive for it.
std::string mounted()
{
    std::string text;
    const int file = ::open("/proc/self/mountinfo", O_RDONLY | O_CLOEXEC);
    if (file < 0)
        return text;
    char part[4096];
    for (ssize_t got = 0; (got = ::read(file, part, sizeof(part))) > 0;)
        text.append(part, size_t(got));
    ::close(file);
    return text;
}
#endif

} // namespace

std::string driveOnWindows(const std::string &path)
{
    std::string name;
    for (const char c : path)
        name += c == '/' ? '\\' : lower(c);
    const auto begins = [&](std::string_view with) { return name.compare(0, with.size(), with) == 0; };
    const bool isLong = begins("\\\\?\\") || begins("\\\\.\\"); // what stands behind these four is taken as it is
    if (begins("\\\\?\\unc\\"))
        name.replace(0, 8, "\\\\");
    else if (isLong)
        name.erase(0, 4);
    if (begins("\\\\"))
        return name.substr(0, name.find('\\', 2));
    if (name.size() > 1 && name[1] == ':')
        return name.substr(0, 2);
    return isLong ? name.substr(0, name.find('\\')) : ""; // a disk without a letter, or a name from where the program stands
}

std::string driveOnLinux(const std::string &path, const std::string &table)
{
    std::string found;
    bool isShared = false;
    for (size_t at = 0; at < table.size();) {
        const size_t ends = std::min(table.find('\n', at), table.size());
        const std::string_view line = std::string_view(table).substr(at, ends - at);
        at = ends + 1;
        // "36 35 98:0 /of /where options more - kind what options": the fifth word is the place.
        std::string_view rest = line, word;
        for (int i = 0; i < 5; ++i) {
            const size_t space = std::min(rest.find(' '), rest.size());
            word = rest.substr(0, space);
            rest.remove_prefix(std::min(space + 1, rest.size()));
        }
        const std::string place = plain(word);
        const bool isWithin = place == "/" ? path.compare(0, 1, "/") == 0
                                           : !place.empty() && path.compare(0, place.size(), place) == 0
                && (path.size() == place.size() || path[place.size()] == '/');
        if (isWithin && place.size() >= found.size()) { // of two in one place the later one lies on top
            found = place;
            isShared = line.find(" - fuse.gvfsd-fuse ") != std::string_view::npos;
        }
    }
    return isShared ? path.substr(0, path.find('/', found.size() + 1)) : found;
}

std::shared_ptr<FileDrive> FileDrive::of(const std::string &path)
{
#ifdef _WIN32
    const std::string name = driveOnWindows(path);
#else
    const std::string name = driveOnLinux(path, mounted());
#endif
    static Mutex mutex; // guards what follows
    // Never taken down: when the program ends, a thread that measures may still ask for it.
    static auto &drives = *new std::map<std::string, std::weak_ptr<FileDrive>>;
    const std::lock_guard lock(mutex);
    std::shared_ptr<FileDrive> drive = drives[name].lock();
    if (!drive) {
        std::erase_if(drives, [](const auto &one) { return one.second.expired(); });
        drives[name] = drive = std::make_shared<FileDrive>();
    }
    return drive;
}

} // namespace srpss_audio
