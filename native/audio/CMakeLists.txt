# The audio core of the music player, _srpss_audio_core: one CPython extension module on the stable ABI, for Windows and
# Linux from the same sources, with no Qt. Compiled only on GitHub (.github/workflows/audio-module.yml, build.py).
# Design: Docs/Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md.
cmake_minimum_required(VERSION 3.26)
project(srpss_audio_core VERSION 0.1.0 LANGUAGES C CXX)

if(NOT CMAKE_SIZEOF_VOID_P EQUAL 8)
    message(FATAL_ERROR "The audio core is built for x86-64 only")
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_C_STANDARD 11)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
set(CMAKE_C_VISIBILITY_PRESET hidden)
set(CMAKE_CXX_VISIBILITY_PRESET hidden)
set(CMAKE_VISIBILITY_INLINES_HIDDEN ON)
# Windows: the C and C++ runtime is built in. The copies already in our processes are PySide6's, older than the compiler
# (rendering/native/runtime_check.py), and the audio core uses the standard library freely.
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded")

find_package(Python 3.10 REQUIRED COMPONENTS Interpreter Development.SABIModule)

set(_sources
    src/module.cpp)

Python_add_library(_srpss_audio_core MODULE USE_SABI 3.10 WITH_SOABI ${_sources})
target_compile_definitions(_srpss_audio_core PRIVATE SRPSS_AUDIO_CORE_VERSION="${PROJECT_VERSION}")
# Samples must come out the same on both systems and in every build: no fast-math, and no multiply-add the source did not
# ask for.
if(MSVC)
    target_compile_options(_srpss_audio_core PRIVATE /W4 /WX /permissive- /Zc:__cplusplus /utf-8 /fp:precise)
else()
    target_compile_options(_srpss_audio_core PRIVATE -Wall -Wextra -Werror -ffp-contract=off)
    # The symbols of the code compiled in stay inside: the process may hold other copies of the same libraries.
    target_link_options(_srpss_audio_core PRIVATE -Wl,--exclude-libs,ALL)
    target_link_libraries(_srpss_audio_core PRIVATE ${CMAKE_DL_LIBS})
endif()
