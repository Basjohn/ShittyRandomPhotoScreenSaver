# The audio core of the music player, _srpss_audio_core: one CPython extension module on the stable ABI, for Windows and
# Linux from the same sources, with no Qt. Compiled only on GitHub (.github/workflows/audio-module.yml, build.py), together
# with its tests, which run the very same object files.
# Design: Docs/Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md.
cmake_minimum_required(VERSION 3.26)
project(srpss_audio_core VERSION 0.9.0 LANGUAGES C CXX)

if(NOT CMAKE_SIZEOF_VOID_P EQUAL 8)
    message(FATAL_ERROR "The audio core is built for x86-64 only")
endif()

set(SRPSS_AUDIO_LIBRARIES "" CACHE PATH "The folder libraries.py has filled")
option(SRPSS_AUDIO_MEMORY_CHECKED "Tests only, stopping at the first bad memory access (gcc)" OFF)
option(SRPSS_AUDIO_SEARCH "The search that learns as well, with SRPSS_AUDIO_MEMORY_CHECKED (clang, Linux)" OFF)
option(SRPSS_AUDIO_NULL_SINK "The null-sink program as well. For the workflow on GitHub's own Linux machines only" OFF)
option(SRPSS_AUDIO_LISTING "The listing program as well. For the workflow on GitHub's own Windows machines only" OFF)
option(SRPSS_AUDIO_LISTENER "The test player's own module as well. For the workflow only" OFF)
option(SRPSS_AUDIO_APP_SOUND "The products' module for their own short sounds as well. For the workflow only" OFF)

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
        list(APPEND _options -fsanitize=address,undefined -fno-sanitize-recover=undefined -fno-omit-frame-pointer)
        add_link_options(-fsanitize=address,undefined)
    endif()
    if(SRPSS_AUDIO_SEARCH)
        # It is told which code a file has reached. A number too large for the kind it is turned into is a fault of its own.
        list(APPEND _options -fsanitize=fuzzer-no-link,float-cast-overflow -fno-sanitize-recover=float-cast-overflow -gline-tables-only)
        add_compile_definitions(SRPSS_AUDIO_SEARCH)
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
srpss_library(ogg ogg)
srpss_library(vorbis vorbis)
target_link_libraries(vorbis INTERFACE ogg)
srpss_library(wavpack wavpack libwavpack wavpackdll)
srpss_library(opus opus)
target_include_directories(opus SYSTEM INTERFACE "${SRPSS_AUDIO_LIBRARIES}/include/opus")
add_library(minimp3 INTERFACE) # one header
target_include_directories(minimp3 SYSTEM INTERFACE "${SRPSS_AUDIO_LIBRARIES}/src/minimp3")

add_library(srpss_audio OBJECT
    src/codecs/aac/aac_channel.cpp
    src/codecs/aac/aac_codec.cpp
    src/codecs/aac/cosine.cpp
    src/codecs/aac/filterbank.cpp
    src/codecs/aac/sbr_bands.cpp
    src/codecs/aac/sbr_data.cpp
    src/codecs/aac/sbr_filterbank.cpp
    src/codecs/aac/sbr_places.cpp
    src/codecs/aac/sbr_upper.cpp
    src/codecs/alac/alac_codec.cpp
    src/codecs/ape/ape_codec.cpp
    src/codecs/ape/ape_filter.cpp
    src/codecs/flac/flac_codec.cpp
    src/codecs/mp3/mp3_codec.cpp
    src/codecs/opus/opus_codec.cpp
    src/codecs/pcm/pcm_codec.cpp
    src/codecs/vorbis/vorbis_codec.cpp
    src/codecs/wavpack/wavpack_codec.cpp
    src/containers/ape_file.cpp
    src/containers/flac_file.cpp
    src/containers/frame_file.cpp
    src/containers/mp4_file.cpp
    src/containers/ogg_file.cpp
    src/containers/open.cpp
    src/containers/pcm_file.cpp
    src/containers/picture.cpp
    src/containers/song_notes.cpp
    src/containers/tags.cpp
    src/containers/wavpack_file.cpp
    src/device/choose.cpp
    src/device/device_output.cpp
    src/engine/deck.cpp
    src/engine/engine.cpp
    src/engine/finish.cpp
    src/engine/memory_output.cpp
    src/engine/mixer.cpp
    src/engine/reel.cpp
    src/engine/render.cpp
    src/engine/ring.cpp
    src/engine/song.cpp
    src/io/behind.cpp
    src/io/drive.cpp
    src/io/file_name.cpp
    src/io/file_reader.cpp
    src/io/file_thread.cpp
    src/io/reader.cpp
    src/io/shared_memory.cpp
    src/io/system_event.cpp
    src/measure.cpp
    src/probe.cpp
    src/sound/alike.cpp
    src/sound/beats.cpp
    src/sound/curve.cpp
    src/sound/equalizer.cpp
    src/sound/fourier.cpp
    src/sound/lift.cpp
    src/sound/limiter.cpp
    src/sound/lows.cpp
    src/sound/meter.cpp
    src/sound/night.cpp
    src/sound/onsets.cpp
    src/sound/resampler.cpp
    src/sound/speakers.cpp
    src/sound/staging.cpp
    src/sound/surround.cpp
    src/sound/true_peak.cpp
    src/sound/voice.cpp
    src/sound/weighing.cpp
    src/track.cpp)
target_compile_options(srpss_audio PRIVATE ${_options})
target_link_libraries(srpss_audio PUBLIC flac minimp3 opus vorbis wavpack)
if(NOT SRPSS_AUDIO_MEMORY_CHECKED)
    target_sources(srpss_audio PRIVATE src/base/memory_watch.cpp)
endif()
if(NOT MSVC)
    find_package(Threads REQUIRED)
    target_link_libraries(srpss_audio PUBLIC Threads::Threads)
else()
    target_link_libraries(srpss_audio PUBLIC advapi32) # who may read the shared memory
endif()

if(NOT SRPSS_AUDIO_MEMORY_CHECKED)
    find_package(Python 3.10 REQUIRED COMPONENTS Interpreter Development.SABIModule)
    # What touches a device is in the modules only: the tests have no way to one.
    set(_devices src/device/pulse.cpp)
    if(WIN32)
        set(_devices src/device/wasapi.cpp)
    endif()
    function(srpss_module name)
        Python_add_library(${name} MODULE USE_SABI 3.10 WITH_SOABI src/module.cpp src/python_engine.cpp src/python_measure.cpp src/python_probe.cpp
                           ${_devices} ${ARGN})
        target_compile_definitions(${name} PRIVATE
            SRPSS_AUDIO_MODULE=${name} SRPSS_AUDIO_MODULE_NAME="${name}" SRPSS_AUDIO_CORE_VERSION="${PROJECT_VERSION}")
        target_compile_options(${name} PRIVATE ${_options})
        target_link_libraries(${name} PRIVATE srpss_audio)
        if(NOT MSVC)
            # The symbols of the code compiled in stay inside: the process may hold other copies of the same libraries.
            target_link_options(${name} PRIVATE -Wl,--exclude-libs,ALL)
            target_link_libraries(${name} PRIVATE ${CMAKE_DL_LIBS})
        else()
            target_link_libraries(${name} PRIVATE avrt ole32)
        endif()
    endfunction()
    srpss_module(_srpss_audio_core)
endif()

# The module of the test player (tools/smp_player.py): the same core, and in it alone somebody's own press on Play opens a
# device (src/device/road.h). The module that everything else loads knows nothing of it.
if(SRPSS_AUDIO_LISTENER)
    if(NOT "$ENV{GITHUB_ACTIONS}" STREQUAL "true" OR SRPSS_AUDIO_MEMORY_CHECKED)
        message(FATAL_ERROR "The test player's module is built by the workflow only")
    endif()
    srpss_module(_srpss_audio_listener src/device/listener.cpp)
    target_compile_definitions(_srpss_audio_listener PRIVATE SRPSS_AUDIO_LISTENER)
endif()

# The module that the products carry (core/audio/app_sounds.py): the same core, and in it alone an app plays its own short
# sounds on a device, once it has admitted itself. Neither of the other two knows of it.
if(SRPSS_AUDIO_APP_SOUND)
    if(NOT "$ENV{GITHUB_ACTIONS}" STREQUAL "true" OR SRPSS_AUDIO_MEMORY_CHECKED)
        message(FATAL_ERROR "The products' module is built by the workflow only")
    endif()
    srpss_module(_srpss_app_sound src/device/app_sound.cpp)
    target_compile_definitions(_srpss_app_sound PRIVATE SRPSS_AUDIO_APP_SOUND)
endif()

# The tests: they make their own files, play into memory and never ship. Nor do the encoders and the second decoders.
file(GLOB _lame_sources CONFIGURE_DEPENDS "${SRPSS_AUDIO_LIBRARIES}/src/lame/libmp3lame/*.c")
add_library(lame STATIC ${_lame_sources})
target_include_directories(lame PRIVATE tests/lame "${SRPSS_AUDIO_LIBRARIES}/src/lame/libmp3lame")
target_include_directories(lame SYSTEM PUBLIC "${SRPSS_AUDIO_LIBRARIES}/src/lame/include")
target_compile_definitions(lame PRIVATE HAVE_CONFIG_H)
target_compile_options(lame PRIVATE $<IF:$<C_COMPILER_ID:MSVC>,/w,-w>)
set(_alac "${SRPSS_AUDIO_LIBRARIES}/src/alac/codec")
add_library(alac STATIC ${_alac}/ALACBitUtilities.c ${_alac}/ALACEncoder.cpp ${_alac}/EndianPortable.c
    ${_alac}/ag_dec.c ${_alac}/ag_enc.c ${_alac}/dp_dec.c ${_alac}/dp_enc.c ${_alac}/matrix_dec.c ${_alac}/matrix_enc.c)
target_include_directories(alac SYSTEM PUBLIC "${_alac}")
target_compile_definitions(alac PUBLIC TARGET_RT_LITTLE_ENDIAN=1)
target_compile_options(alac PRIVATE $<IF:$<C_COMPILER_ID:MSVC>,/w,-w>)
# Monkey's Audio's own SDK: the files that its own build script names for this processor, without its Windows library.
set(_ape "${SRPSS_AUDIO_LIBRARIES}/src/ape/Source")
set(_ape_sources)
foreach(_name BufferIO CharacterHelper CircleBuffer CPUFeatures CRC GlobalFunctions MemoryIO Semaphore Thread WholeFileIO)
    list(APPEND _ape_sources "${_ape}/Shared/${_name}.cpp")
endforeach()
list(APPEND _ape_sources "${_ape}/Shared/$<IF:$<BOOL:${WIN32}>,WinFileIO,StdLibFileIO>.cpp")
foreach(_name APECompress APECompressCore APECompressCreate APEDecompress APEDecompressCore APEHeader APEInfo APELink APETag
        BitArray FloatTransform Interim MACLib MACProgressHelper MD5 NewPredictor NNFilter NNFilterAVX2 NNFilterAVX512
        NNFilterGeneric NNFilterSSE2 NNFilterSSE4.1 Prepare UnBitArray UnBitArrayBase WAVInputSource
        Old/AntiPredictorExtraHighOld Old/AntiPredictorFastOld Old/AntiPredictorHighOld Old/AntiPredictorNormalOld
        Old/AntiPredictorOld Old/APEDecompressCoreOld Old/APEDecompressOld Old/NewPredictorOld Old/UnBitArrayOld Old/UnMACOld)
    list(APPEND _ape_sources "${_ape}/MACLib/${_name}.cpp")
endforeach()
add_library(ape STATIC ${_ape_sources})
target_include_directories(ape SYSTEM PUBLIC "${_ape}/MACLib" "${_ape}/Shared")
target_compile_definitions(ape PUBLIC $<IF:$<BOOL:${WIN32}>,PLATFORM_WINDOWS,PLATFORM_LINUX>)
target_compile_options(ape PRIVATE $<IF:$<CXX_COMPILER_ID:MSVC>,/w,-w>)
if(NOT MSVC)
    set_source_files_properties("${_ape}/MACLib/NNFilterAVX512.cpp" PROPERTIES COMPILE_OPTIONS "-mavx512dq;-mavx512bw")
    set_source_files_properties("${_ape}/MACLib/NNFilterAVX2.cpp" PROPERTIES COMPILE_OPTIONS "-mavx2")
    set_source_files_properties("${_ape}/MACLib/NNFilterSSE4.1.cpp" PROPERTIES COMPILE_OPTIONS "-msse4.1")
    target_link_libraries(ape PUBLIC Threads::Threads)
endif()
srpss_library(mpg123 mpg123 libmpg123)
if(WIN32)
    target_link_libraries(mpg123 INTERFACE shlwapi)
endif()
srpss_library(vorbisenc vorbisenc)
srpss_library(vorbisfile vorbisfile)

add_executable(srpss_audio_tests
    src/device/app_sound.cpp # both roads with no device behind them but pretended ones
    src/device/listener.cpp
    tests/aac_test.cpp
    tests/alac_test.cpp
    tests/ape_pack.cpp
    tests/ape_sdk.cpp
    tests/ape_test.cpp
    tests/beats_test.cpp
    tests/damage_test.cpp
    tests/device_test.cpp
    tests/engine_test.cpp
    tests/equalizer_test.cpp
    tests/event_test.cpp
    tests/file_test.cpp
    tests/flac_test.cpp
    tests/harness.cpp
    tests/join_test.cpp
    tests/limiter_test.cpp
    tests/listing/guard_test.cpp
    tests/loudness_test.cpp
    tests/main.cpp
    tests/measure_test.cpp
    tests/mp3_test.cpp
    tests/night_test.cpp
    tests/null_sink/guard_test.cpp
    tests/opening_test.cpp
    tests/opus_test.cpp
    tests/pcm_test.cpp
    tests/pretended.cpp
    tests/probe_test.cpp
    tests/ring_test.cpp
    tests/crossed.cpp
    tests/rounded.cpp
    tests/sbr_test.cpp
    tests/patience_test.cpp
    tests/shortage_test.cpp
    tests/sound_test.cpp
    tests/staging_test.cpp
    tests/stop_test.cpp
    tests/unpack.cpp
    tests/voice_test.cpp
    tests/vorbis_test.cpp
    tests/wavpack_test.cpp)
target_compile_options(srpss_audio_tests PRIVATE ${_options})
target_link_libraries(srpss_audio_tests PRIVATE srpss_audio alac ape lame mpg123 vorbisenc vorbisfile vorbis)
# A recorded sound of the program's own, next to all the computed ones.
target_compile_definitions(srpss_audio_tests PRIVATE
    SRPSS_AUDIO_RECORDED="${CMAKE_CURRENT_SOURCE_DIR}/../../resources/jedimodeyall.mp3")

# The search that learns: libFuzzer asks this program of file after file (tests/search/main.cpp, search.py).
if(SRPSS_AUDIO_SEARCH)
    if(NOT CMAKE_CXX_COMPILER_ID STREQUAL "Clang" OR NOT SRPSS_AUDIO_MEMORY_CHECKED)
        message(FATAL_ERROR "The search is built by clang and with SRPSS_AUDIO_MEMORY_CHECKED")
    endif()
    add_executable(srpss_audio_search
        tests/harness.cpp
        tests/search/main.cpp
        tests/unpack.cpp)
    target_compile_options(srpss_audio_search PRIVATE ${_options})
    target_link_options(srpss_audio_search PRIVATE -fsanitize=fuzzer)
    target_link_libraries(srpss_audio_search PRIVATE srpss_audio ogg)
endif()

# The whole player on a sound server that leads nowhere. It refuses to run anywhere but on GitHub's own Linux machines
# (tests/null_sink/guard.h), and here it is not even built anywhere else.
if(SRPSS_AUDIO_NULL_SINK)
    if(NOT "$ENV{GITHUB_ACTIONS}" STREQUAL "true" OR NOT CMAKE_SYSTEM_NAME STREQUAL "Linux")
        message(FATAL_ERROR "The null-sink program is built by the workflow only")
    endif()
    add_executable(srpss_audio_null_sink
        src/device/app_sound.cpp
        src/device/pulse.cpp
        tests/harness.cpp
        tests/null_sink/main.cpp
        tests/unpack.cpp)
    target_compile_options(srpss_audio_null_sink PRIVATE ${_options})
    target_link_libraries(srpss_audio_null_sink PRIVATE srpss_audio pulse-simple pulse ${CMAKE_DL_LIBS})
endif()

# What the module says about Windows' sound devices, none of which it opens. It refuses to run anywhere but on GitHub's own
# Windows machines (tests/listing/guard.h), and here it is not even built anywhere else.
if(SRPSS_AUDIO_LISTING)
    if(NOT "$ENV{GITHUB_ACTIONS}" STREQUAL "true" OR NOT WIN32)
        message(FATAL_ERROR "The listing program is built by the workflow only")
    endif()
    add_executable(srpss_audio_listing
        src/device/wasapi.cpp
        tests/harness.cpp
        tests/listing/main.cpp
        tests/unpack.cpp)
    target_compile_options(srpss_audio_listing PRIVATE ${_options})
    target_link_libraries(srpss_audio_listing PRIVATE srpss_audio avrt ole32)
endif()

# Opus' own conformance tool, for the second judge (judge.py).
add_executable(opus_compare "${SRPSS_AUDIO_LIBRARIES}/src/opus/src/opus_compare.c")
target_compile_options(opus_compare PRIVATE $<IF:$<C_COMPILER_ID:MSVC>,/w,-w>)
if(NOT MSVC)
    target_link_libraries(opus_compare PRIVATE m)
endif()
