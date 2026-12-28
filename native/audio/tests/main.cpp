#include <cstdio>
#include <cstring>

#include "ape.h"

int main(int argc, char **argv)
{
    const char *const what = argc > 2 ? argv[1] : "";
    const bool packs = std::strcmp(what, "--pack") == 0, rounds = argc > 3 && std::strcmp(what, "--rounded") == 0;
    if (!packs && !rounds && std::strcmp(what, "--draw") != 0)
        return test::program(argc, argv);
    try {
        return packs ? test::pack(argc, argv) : rounds ? test::rounded(argv[2], argv[3]) : test::draw(argv[2], 54);
    } catch (const test::Failure &failed) {
        std::printf("%s\n", failed.text.c_str());
        return 1;
    }
}
