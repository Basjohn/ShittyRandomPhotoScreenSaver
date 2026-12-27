#pragma once

// Which compiler this is. A module says it of itself (runtime_info), and a machine is asked for its own the same way
// (native/audio/compiler.cpp): a product takes an earlier build of the module only where both say the same.
#if defined(_MSC_VER)
#define SRPSS_COMPILER "msvc"
#define SRPSS_COMPILER_VERSION int(_MSC_FULL_VER)
#elif defined(__clang__)
#define SRPSS_COMPILER "clang"
#define SRPSS_COMPILER_VERSION (__clang_major__ * 10000 + __clang_minor__ * 100 + __clang_patchlevel__)
#else
#define SRPSS_COMPILER "gcc"
#define SRPSS_COMPILER_VERSION (__GNUC__ * 10000 + __GNUC_MINOR__ * 100 + __GNUC_PATCHLEVEL__)
#endif
