// srpss_audio_tests [--json FILE] [--scratch DIR] [--effort N] [--seed WORD [--round N]] [--only NAME]...
// srpss_audio_tests --starts DIR --only NAME...    (what survive() would damage goes into this folder: search.py)
// srpss_audio_tests --unpack FILE --to FILE [--again FILE] [--jumps N]        (unpack.cpp)
#include "harness.h"

#include <chrono>
#include <condition_variable>
#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <fstream>
#include <mutex>
#include <thread>
#include <vector>

#ifdef _WIN32
#include <io.h>
#else
#include <unistd.h>
#endif
#ifdef SRPSS_AUDIO_CHECKER
#include <sanitizer/common_interface_defs.h>
#endif

namespace test {

namespace {

struct Entry {
    const char *name;
    void (*run)();
};
std::vector<Entry> &entries()
{
    static std::vector<Entry> all;
    return all;
}

// What the program is at just now. The lock is for the watchdog, who looks at it from outside.
struct Now {
    std::mutex mutex;
    std::string test;
    std::vector<std::string> cases;
};
Now &now()
{
    static Now &all = *new Now; // never taken down: the last line may be written after everything else is
    return all;
}

// The last line of a program that does not come to its end: which test it was in, and at what. Whoever makes damaged files
// by chance needs that to make the same one again. Nothing here takes memory or a lock, printf's included: a program whose
// memory is broken may have stopped in the middle of either, and then this would wait for ever.
void lastLine(const char *what, bool withCases = true)
{
    char line[2000];
    size_t n = 0;
    const auto add = [&](const char *text) {
        while (*text && n + 1 < sizeof line)
            line[n++] = *text++;
    };
    add(what), add(" "), add(now().test.c_str());
    if (withCases)
        for (const std::string &open : now().cases)
            add(" ["), add(open.c_str()), add("]");
    line[n++] = '\n';
#ifdef _WIN32
    (void)_write(1, line, unsigned(n));
#else
    [[maybe_unused]] const ssize_t done = ::write(1, line, n);
#endif
}

void sayWhereItBreaks()
{
#ifdef SRPSS_AUDIO_CHECKER
    __sanitizer_set_death_callback([] { lastLine("BREAKS "); }); // it finds what is wrong by itself, and tells it first
#else
    for (const int kind : { SIGSEGV, SIGFPE, SIGILL, SIGABRT })
        std::signal(kind, [](int raised) {
            std::signal(raised, SIG_DFL);
            lastLine("BREAKS ");
            std::raise(raised);
        });
#endif
}

std::string scratchFolder = ".", starts, notes, runsWord = "always";
int howMany = 20, oneRound = -1;

} // namespace

std::string inQuotes(const std::string &text)
{
    std::string out = "\"";
    for (const char c : text) {
        if (c == '"' || c == '\\')
            out += '\\';
        out += (static_cast<unsigned char>(c) < 0x20) ? ' ' : c;
    }
    return out + "\"";
}

namespace {

// Ends the program when one test takes far too long: a hang is a result too, and the runner's hours are not for it.
class Watchdog {
public:
    explicit Watchdog(int seconds) : thread_([this, seconds] { watch(seconds); }) { }
    ~Watchdog()
    {
        {
            std::lock_guard lock(mutex_);
            done_ = true;
        }
        changed_.notify_all();
        thread_.join();
    }
    void begin()
    {
        std::lock_guard lock(mutex_);
        ++turn_;
        changed_.notify_all();
    }

private:
    void watch(int seconds)
    {
#ifdef __SANITIZE_THREAD__
        seconds *= 15; // under the thread checker everything takes ten times as long
#endif
        std::unique_lock lock(mutex_);
        while (!done_) {
            const int turn = turn_;
            if (!changed_.wait_for(lock, std::chrono::seconds(seconds), [&] { return done_ || turn_ != turn; })) {
                // Who hangs may hold this one, too: then its cases may be half written, and only the test is named.
                std::unique_lock still(now().mutex, std::try_to_lock);
                lastLine("HANGS  ", still.owns_lock());
                std::_Exit(3);
            }
        }
    }

    std::mutex mutex_;
    std::condition_variable changed_;
    int turn_ = 0;
    bool done_ = false;
    std::thread thread_;
};

} // namespace

Registration::Registration(const char *name, void (*run)()) { entries().push_back({ name, run }); }
Case::Case(const std::string &text)
{
    std::lock_guard lock(now().mutex);
    now().cases.push_back(text);
}
Case::~Case()
{
    std::lock_guard lock(now().mutex);
    now().cases.pop_back();
}
void note(const std::string &text) { notes += (notes.empty() ? "" : "; ") + text; }
std::string scratch() { return scratchFolder; }
int effort() { return howMany; }
const std::string &wordOfRun() { return runsWord; }
int onlyRound() { return oneRound; }
const std::string &startsFolder() { return starts; }

uint64_t seedOf(const std::string &text)
{
    uint64_t sum = 0xCBF29CE484222325ull; // FNV-1a
    for (const char letter : text)
        sum = (sum ^ uint8_t(letter)) * 0x100000001B3ull;
    return sum;
}

void fail(const char *file, int line, const std::string &text)
{
    std::string name = file;
    name = name.substr(name.find_last_of("/\\") + 1);
    std::string where;
    for (const std::string &open : now().cases)
        where += "[" + open + "] ";
    throw Failure { where + name + ":" + std::to_string(line) + ": " + text };
}

int program(int argc, char **argv)
{
    std::string json, from, to, again, asked;
    std::vector<std::string> only;
    int jumps = 0;
    uint64_t part = 0;
    for (int i = 1; i + 1 < argc; i += 2) {
        const std::string option = argv[i], value = argv[i + 1];
        if (option == "--json")
            json = value;
        else if (option == "--scratch")
            scratchFolder = value;
        else if (option == "--effort")
            howMany = std::atoi(value.c_str());
        else if (option == "--seed")
            runsWord = value;
        else if (option == "--starts")
            starts = value;
        else if (option == "--round")
            oneRound = std::atoi(value.c_str());
        else if (option == "--only")
            only.push_back(value);
        else if (option == "--unpack")
            from = value;
        else if (option == "--tell")
            asked = value;
        else if (option == "--to")
            to = value;
        else if (option == "--again")
            again = value;
        else if (option == "--jumps")
            jumps = std::atoi(value.c_str());
        else if (option == "--part")
            part = std::strtoull(value.c_str(), nullptr, 10);
    }
    if (!from.empty() || !asked.empty()) {
        try {
            return asked.empty() ? unpack(from, to, again, jumps, part) : tell(asked, to);
        } catch (const Failure &caught) {
            std::printf("%s\n", caught.text.c_str());
            return 1;
        }
    }

    sayWhereItBreaks();
    Watchdog watchdog(howMany > 100 ? 900 : 60);
    std::string results;
    int run = 0, failed = 0;
    for (const Entry &entry : entries()) {
        bool wanted = only.empty();
        for (const std::string &name : only)
            wanted = wanted || name == entry.name;
        if (!wanted)
            continue;
        {
            std::lock_guard lock(now().mutex);
            now().test = entry.name;
        }
        watchdog.begin();
        const auto began = std::chrono::steady_clock::now();
        std::string failure;
        notes.clear();
        try {
            entry.run();
        } catch (const Failure &caught) {
            failure = caught.text;
        } catch (const std::exception &caught) {
            failure = std::string("exception: ") + caught.what();
        }
        const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - began).count();
        ++run;
        failed += failure.empty() ? 0 : 1;
        std::printf("%s %6.2f s  %s%s%s%s%s\n", failure.empty() ? "passed" : "FAILED", seconds, entry.name,
                    notes.empty() ? "" : "\n        ", notes.c_str(), failure.empty() ? "" : "\n        ", failure.c_str());
        std::fflush(stdout);
        char number[32];
        std::snprintf(number, sizeof number, "%.3f", seconds);
        results += (results.empty() ? "\n    " : ",\n    ") + inQuotes(entry.name) + ": {\"ok\": "
            + (failure.empty() ? "true" : "false") + ", \"seconds\": " + number + ", \"notes\": " + inQuotes(notes) + ", \"failure\": " + inQuotes(failure) + "}";
    }
    // A name nobody knows must not pass as "nothing failed".
    const bool ok = failed == 0 && run > 0 && (only.empty() || run >= int(only.size()));
    std::printf("%d tests, %d failed. The damaged files: --seed %s\n", run, failed, runsWord.c_str());
    if (!json.empty()) {
        std::ofstream file(json, std::ios::binary);
        file << "{\n  \"ok\": " << (ok ? "true" : "false") << ",\n  \"tests\": {" << results << "\n  }\n}\n";
        if (!file.flush())
            return 2;
    }
    return ok ? 0 : 1;
}

} // namespace test
