# The audio core of the music player, _srpss_audio_core: one CPython extension module on the stable ABI, for Windows and
# Linux from the same sources, with no Qt. Compiled only on GitHub (.github/workflows/audio-module.yml, build.py), together
# with its tests, which run the very same object files.
# Design: Docs/Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md.
cmake_minimum_required(VERSION 3.26)
project(srpss_audio_core VERSION 0.2.0 LANGUAGES C CXX)

if(NOT CMAKE_SIZEOF_VOID_P EQUAL 8)
    message(FATAL_ERROR "The audio core is built for x86-64 only")
endif()

set(SRPSS_AUDIO_LIBRARIES "" CACHE PATH "The folder libraries.py has filled")
option(SRPSS_AUDIO_MEMORY_CHECKED "Tests only, stopping at the first bad memory access (gcc)" OFF)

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

# Samples must come out the same on both systems and in every build: no fast-math, and no multiply-add the source did not
# ask for.
if(MSVC)
    set(_options /W4 /WX /permissive- /Zc:__cplusplus /utf-8 /fp:precise)
else()
    set(_options -Wall -Wextra -Werror -ffp-contract=off)
    if(SRPSS_AUDIO_MEMORY_CHECKED)
        add_compile_options(-fsanitize=address,undefined -fno-sanitize-recover=undefined -fno-omit-frame-pointer)
        add_link_options(-fsanitize=address,undefined)
    endif()
endif()

# A static library from libraries.py, with its headers as a system's, whose warnings are not ours.
function(srpss_library name)
    add_library(${name} STATIC IMPORTED)
    find_library(_file_${name} NAMES ${ARGN} PATHS "${SRPSS_AUDIO_LIBRARIES}/lib" NO_DEFAULT_PATH REQUIRED)
    set_target_properties(${name} PROPERTIES IMPORTED_LOCATION "${_file_${name}}")
    target_include_directories(${name} SYSTEM INTERFACE "${SRPSS_AUDIO_LIBRARIES}/include")
endfunction()

srpss_library(flac FLAC)
target_compile_definitions(flac INTERFACE FLAC__NO_DLL)

add_library(srpss_audio OBJECT
    src/codecs/flac/flac_codec.cpp
    src/codecs/pcm/pcm_codec.cpp
    src/containers/flac_file.cpp
    src/containers/open.cpp
    src/containers/pcm_file.cpp
    src/engine/deck.cpp
    src/engine/engine.cpp
    src/engine/memory_output.cpp
    src/engine/mixer.cpp
    src/engine/render.cpp
    src/io/file_reader.cpp
    src/track.cpp)
target_compile_options(srpss_audio PRIVATE ${_options})
target_link_libraries(srpss_audio PUBLIC flac)
if(NOT SRPSS_AUDIO_MEMORY_CHECKED)
    target_sources(srpss_audio PRIVATE src/base/memory_watch.cpp)
endif()
if(NOT MSVC)
    find_package(Threads REQUIRED)
    target_link_libraries(srpss_audio PUBLIC Threads::Threads)
endif()

if(NOT SRPSS_AUDIO_MEMORY_CHECKED)
    find_package(Python 3.10 REQUIRED COMPONENTS Interpreter Development.SABIModule)
    Python_add_library(_srpss_audio_core MODULE USE_SABI 3.10 WITH_SOABI src/module.cpp src/python_engine.cpp)
    target_compile_definitions(_srpss_audio_core PRIVATE SRPSS_AUDIO_CORE_VERSION="${PROJECT_VERSION}")
    target_compile_options(_srpss_audio_core PRIVATE ${_options})
    target_link_libraries(_srpss_audio_core PRIVATE srpss_audio)
    if(NOT MSVC)
        # The symbols of the code compiled in stay inside: the process may hold other copies of the same libraries.
        target_link_options(_srpss_audio_core PRIVATE -Wl,--exclude-libs,ALL)
        target_link_libraries(_srpss_audio_core PRIVATE ${CMAKE_DL_LIBS})
    endif()
endif()

# The tests: they make their own files, play into memory and never ship.
add_executable(srpss_audio_tests
    tests/engine_test.cpp
    tests/file_test.cpp
    tests/flac_test.cpp
    tests/harness.cpp
    tests/pcm_test.cpp)
target_compile_options(srpss_audio_tests PRIVATE ${_options})
target_link_libraries(srpss_audio_tests PRIVATE srpss_audio)
