#include <cstdio>
#include <cstring>
#include <exception>

#include "ape.h"

int main(int argc, char **argv)
{
    if (argc < 2 || std::strcmp(argv[1], "--pack") != 0)
        return test::program(argc, argv);
    try {
        return test::pack(argc, argv);
    } catch (...) { // a check inside it failed, which is no std::exception
        std::printf("Monkey's Audio could not pack it\n");
        return 1;
    }
}
