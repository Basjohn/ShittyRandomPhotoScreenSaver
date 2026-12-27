// Says which compiler has built it, in the words of the module's manifest (native/audio/build.py --compiler).
#include "src/compiler.h"

#include <cstdio>

int main()
{
    std::printf("{\"id\": \"%s\", \"version\": %d}\n", SRPSS_COMPILER, SRPSS_COMPILER_VERSION);
}
