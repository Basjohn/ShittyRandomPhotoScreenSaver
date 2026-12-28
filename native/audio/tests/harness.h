#pragma once

#include <cmath>
#include <cstdint>
#include <sstream>
#include <string>
#include <vector>

// The audio core's tests, a program of its own: it computes its sounds, makes its files, plays into memory and opens no
// device. Every check is one of behaviour; controls.json names the code each of the important ones guards.
// Whether a checker of memory or threads is built in. The compilers say so in two ways.
#if defined(__SANITIZE_ADDRESS__) || defined(__SANITIZE_THREAD__)
#define SRPSS_AUDIO_CHECKER
#elif defined(__has_feature)
#if __has_feature(address_sanitizer) || __has_feature(thread_sanitizer)
#define SRPSS_AUDIO_CHECKER
#endif
#endif

namespace test {

struct Registration {
    Registration(const char *name, void (*run)());
};

// What a loop is at just now, named in a failure.
struct Case {
    explicit Case(const std::string &text);
    ~Case();
    Case(const Case &) = delete;
    Case &operator=(const Case &) = delete;
};

struct Failure { // what fail() throws
    std::string text;
};
[[noreturn]] void fail(const char *file, int line, const std::string &text);

template <typename A, typename B>
void same(const A &a, const B &b, const char *file, int line, const char *text)
{
    if (a == b)
        return;
    std::ostringstream out;
    out << text << ": " << a << " is not " << b;
    fail(file, line, out.str());
}

void note(const std::string &text); // a figure for the report, also when the test passes

std::string scratch(); // a folder for tests that need a real file
int effort();          // how many rounds of random damage: more in the memory-checked build
// What the damage is drawn from: on GitHub's machines the build's token, so that each build tries other files, and else a
// fixed word. A failure says which word and which round it was: `--only TEST --seed WORD --round N` does that one alone again.
const std::string &wordOfRun();
int onlyRound(); // -1: all of them
const std::string &startsFolder(); // where files that are to be damaged go instead of being damaged. Empty: nowhere
uint64_t seedOf(const std::string &text);

int program(int argc, char **argv); // everything main() does

// For the second judge (unpack.cpp).
int unpack(const std::string &from, const std::string &to, const std::string &again, int jumps, uint64_t part);
// These three main.cpp asks for: sbr_test.cpp, rounded.cpp and crossed.cpp.
int draw(const std::string &folder, int count);
int rounded(const std::string &from, const std::string &to);
int crossOut(const std::string &from, const std::string &to);

// What 32 bit roundings make of an HE-AAC file, by the format's plain formulas (rounded.cpp).
struct Rounding {
    size_t channels;
    std::vector<float> off; // how far each sample is from the exact one: all of them, once for each round
    double apart, loudest;  // how far the core's sound is from the exact one, at most, and the loudest sample
};
Rounding rounding(const std::vector<uint8_t> &file, int rounds);
// A file of HE-AAC v2 whose packets no longer say that there are two sides (crossed.cpp). `marks`: in how many of them that stood.
std::vector<uint8_t> crossedOut(std::vector<uint8_t> file, int &marks);

// The larger one, or the one that is no number, which std::max(most, value) would leave out: a sound that is none would pass.
template <typename T>
T larger(T most, T value)
{
    return std::isnan(most) || value <= most ? most : value;
}

} // namespace test

#define TEST(name)                                                                                                       \
    static void name();                                                                                                  \
    static const test::Registration name##_registration(#name, name);                                                    \
    static void name()
#define CHECK(condition)                                                                                                 \
    do {                                                                                                                 \
        if (!(condition))                                                                                                \
            test::fail(__FILE__, __LINE__, #condition);                                                                  \
    } while (false)
#define CHECK_SAME(a, b) test::same(a, b, __FILE__, __LINE__, #a " and " #b)
