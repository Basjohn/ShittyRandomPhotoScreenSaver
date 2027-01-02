# The SRPSS native core (Current_Plan.md item 8b, N2.1; decision D5.7): the product's CPython extension module
# _srpss_native_core (stable ABI, abi3), loaded into our PySide6 process and imported only by rendering/native/.
# Compiled only by .github/workflows/native-module.yml on GitHub (build.cmd is its one CMake invocation).
cmake_minimum_required(VERSION 3.26)
project(srpss_native_core VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# The Qt guard: the module must be compiled against exactly the Qt that PySide6
# ships (PySide6.QtCore.qVersion()), because QRhi carries no compatibility guarantee. One value for the whole
# repository: requirements.txt's PySide6==x.y.z pin (tools/native_sdk_fetch.py fetches that Qt's SDK; the build
# manifest is checked against the same pin).
set(_requirements "${CMAKE_CURRENT_SOURCE_DIR}/../../requirements.txt")
file(STRINGS "${_requirements}" _pyside6_pin REGEX "^PySide6==")
string(REGEX MATCH "^PySide6==([0-9]+\\.[0-9]+\\.[0-9]+)" _pyside6_match "${_pyside6_pin}")
if(NOT CMAKE_MATCH_1)
    message(FATAL_ERROR "${_requirements} pins no PySide6==x.y.z")
endif()
set(CORE_QT_VERSION "${CMAKE_MATCH_1}")

set(CORE_QSB "" CACHE FILEPATH "qsb.exe shipped in the PySide6 package")
set(CORE_VULKAN_INCLUDE "" CACHE PATH "Vulkan-Headers include dir (vulkan/vulkan.h)")
if(CORE_VULKAN_INCLUDE)
    # Lets Qt's own WrapVulkanHeaders lookup succeed (QVulkanInstance needs vulkan.h; D6 lives in this module).
    set(Vulkan_INCLUDE_DIR "${CORE_VULKAN_INCLUDE}" CACHE PATH "" FORCE)
endif()

# QuickPrivate (N3.6): the hidden host's rebuild after a device loss destroys its render control's QRhi
# (QQuickRenderControlPrivate::resetRhi); its private headers need the Core and Qml private modules as well.
find_package(Qt6 REQUIRED COMPONENTS Core CorePrivate Gui GuiPrivate Qml QmlPrivate Quick QuickPrivate)
if(NOT Qt6_VERSION VERSION_EQUAL CORE_QT_VERSION)
    message(FATAL_ERROR "Qt SDK ${Qt6_VERSION} != PySide6's Qt ${CORE_QT_VERSION}")
endif()

find_package(Python 3.10 REQUIRED COMPONENTS Interpreter Development.SABIModule)

if(NOT EXISTS "${CORE_QSB}")
    message(FATAL_ERROR "Set CORE_QSB to PySide6's qsb.exe")
endif()
if(NOT EXISTS "${CORE_VULKAN_INCLUDE}/vulkan/vulkan.h")
    message(FATAL_ERROR "Set CORE_VULKAN_INCLUDE to a Vulkan-Headers include directory")
endif()

# Shaders: every file in shaders/ (GLSL 440: .vert, .frag, .comp) is baked by PySide6's qsb for every shipped
# backend (SPIR-V, GLSL 430, HLSL 5.0, MSL 1.2; N1.7) into generated/<file>.qsb and embedded in the module, so a
# frozen build needs no data files. The workflow's staging requires one .qsb per shader source. Before the bake the
# conventions include (shaders/srpss_conventions.glsl, the production text; N0.3 rule 3) is spliced in at the line
# "//@srpss_conventions" and the defocus step's rule (shaders/defocus_rule.glsl) at "//@srpss_defocus"
# (cmake/compose_shader.cmake): qsb has no include path.
set(_gen "${CMAKE_CURRENT_BINARY_DIR}/generated")
file(MAKE_DIRECTORY "${_gen}")
file(MAKE_DIRECTORY "${_gen}/composed")
set(_conventions "${CMAKE_CURRENT_SOURCE_DIR}/shaders/srpss_conventions.glsl")
set(_defocus "${CMAKE_CURRENT_SOURCE_DIR}/shaders/defocus_rule.glsl")
file(GLOB _shader_sources CONFIGURE_DEPENDS
    "${CMAKE_CURRENT_SOURCE_DIR}/shaders/*.vert"
    "${CMAKE_CURRENT_SOURCE_DIR}/shaders/*.frag"
    "${CMAKE_CURRENT_SOURCE_DIR}/shaders/*.comp")
# The product's own shader files a native renderer draws, baked from where the Python renderer reads them (one source
# for both; N2.5): embedded like the core's, not staged as separate .qsb files (the staging covers shaders/ only).
set(_product_shader_sources
    "${CMAKE_CURRENT_SOURCE_DIR}/../../widgets/spotify_visualizer/shaders/spectrum.frag")
set(_shader_headers)
set(_shader_includes "#pragma once\n")
set(_shader_rows)
foreach(_src ${_shader_sources} ${_product_shader_sources} composite_resume.frag)
    get_filename_component(_file "${_src}" NAME)
    set(_defines)
    if(_file STREQUAL "composite_resume.frag")
        set(_src "${CMAKE_CURRENT_SOURCE_DIR}/shaders/composite.frag")
        set(_defines -D RESUME_BLEND)
    endif()
    string(MAKE_C_IDENTIFIER "${_file}_qsb" _symbol)
    set(_composed "${_gen}/composed/${_file}")
    set(_qsb "${_gen}/${_file}.qsb")
    set(_hdr "${_gen}/${_symbol}.h")
    add_custom_command(
        OUTPUT "${_qsb}" "${_hdr}"
        COMMAND "${CMAKE_COMMAND}" -DINPUT=${_src} -DOUTPUT=${_composed} -DCONVENTIONS=${_conventions}
                -DDEFOCUS=${_defocus} -P "${CMAKE_CURRENT_SOURCE_DIR}/cmake/compose_shader.cmake"
        COMMAND "${CORE_QSB}" ${_defines} --glsl 430 --hlsl 50 --msl 12 -o "${_qsb}" "${_composed}"
        COMMAND "${CMAKE_COMMAND}" -DINPUT=${_qsb} -DOUTPUT=${_hdr} -DSYMBOL=${_symbol}
                -P "${CMAKE_CURRENT_SOURCE_DIR}/cmake/embed_file.cmake"
        DEPENDS "${_src}" "${_conventions}" "${_defocus}" "${CMAKE_CURRENT_SOURCE_DIR}/cmake/compose_shader.cmake"
                "${CMAKE_CURRENT_SOURCE_DIR}/cmake/embed_file.cmake"
        COMMENT "qsb ${_file}"
        VERBATIM)
    list(APPEND _shader_headers "${_hdr}")
    string(APPEND _shader_includes "#include \"${_symbol}.h\"\n")
    string(APPEND _shader_rows "    { \"${_file}\", ${_symbol}, ${_symbol}_size },\n")
endforeach()
# The table (src/core_shader_files.h): the core's shaders are in no pack, so a list of recipes finds them here (ABI 92).
file(WRITE "${_gen}/core_shaders.h.in" "${_shader_includes}\nnamespace srpss_core {\n\nstruct CoreShaderFile\n{\n    const char *name;\n    const unsigned char *data;\n    unsigned int size;\n};\ninline constexpr CoreShaderFile kCoreShaderFiles[] = {\n${_shader_rows}};\n\n} // namespace srpss_core\n")
configure_file("${_gen}/core_shaders.h.in" "${_gen}/core_shaders.h" COPYONLY)

set(_sources
    src/module.cpp
    src/host_adapter.cpp
    src/frame_driver.cpp
    src/frame_work.cpp
    src/phase_stamps.cpp
    src/gpu_timer.cpp
    src/surfaces.cpp
    src/composite.cpp
    src/backdrop.cpp
    src/spectrum.cpp
    src/stream_source.cpp
    src/mode_schema.cpp
    src/mode_content.cpp
    src/mode_program.cpp
    src/scene_targets.cpp
    src/mip_chain.cpp
    src/cube_prefilter.cpp
    src/mesh_buffers.cpp
    src/mesh_shader_pass.cpp
    src/compute_passes.cpp
    src/field_recipe.cpp
    src/geometry_arena.cpp
    src/post_stages.cpp
    src/job_service.cpp
    src/pipeline_cache.cpp
    src/pipeline_door.cpp
    src/pipeline_prepare.cpp
    src/pipeline_prime.cpp
    src/pipeline_recipe.cpp
    src/rhi_owned.cpp
    src/item_notifier.cpp
    src/program_blocks.cpp
    src/packet_reader.cpp
    src/targets.cpp
    src/window_frame.cpp
    src/gl_sampler_state.cpp
    src/gl_warm.cpp
    src/conventions.cpp
    src/vulkan_context.cpp
    src/upscalers.cpp
    src/scene_upscale.cpp
    src/thread_probe.cpp
    src/process_counters.cpp
    src/module_shared.cpp
    src/upscaler_libraries.cpp
    # What only checks, tools and tests ask for.
    src/module_harness.cpp
    src/module_harness_reader.cpp
    src/module_harness_switches.cpp
    src/module_harness_window.cpp
    src/harness_switches.cpp
    src/frame_driver_harness.cpp
    src/probe_pass_harness.cpp
    src/load_pass_harness.cpp
    src/simulations_harness.cpp
    src/job_service_harness.cpp
    src/pipeline_cache_harness.cpp
    src/pipeline_door_harness.cpp
    src/upscalers_harness.cpp
    src/vulkan_harness.cpp
    ${_shader_headers})

# Stable ABI (abi3) like PySide6 itself: one .pyd for every CPython >= 3.10.
Python_add_library(_srpss_native_core MODULE USE_SABI 3.10 WITH_SOABI ${_sources})
target_include_directories(_srpss_native_core PRIVATE "${_gen}" "${CORE_VULKAN_INCLUDE}")
target_compile_definitions(_srpss_native_core PRIVATE
    QT_NO_KEYWORDS
    SRPSS_NATIVE_CORE_VERSION="${PROJECT_VERSION}")
target_link_libraries(_srpss_native_core PRIVATE Qt6::Core Qt6::Gui Qt6::GuiPrivate Qt6::Qml Qt6::Quick
                      Qt6::QuickPrivate)

# The upscalers (19 Dec; Docs/Guides/Upscalers_DLSS_FSR.md): NVIDIA DLSS (NGX, static, its runtime loaded by NGX) and
# AMD FSR (FFX API, its loader loaded at runtime from the module's folder, never linked: AMD's signed DLLs on Windows,
# libamd_fidelityfx_loader_vk.so built from AMD's source on Linux), each built in only where
# tools/native_sdk_fetch.py placed its pinned files; absent, the core builds and reports it unavailable. Their runtime
# libraries and licences go to <build>/upscaler_runtime, which staging places beside the module.
set(CORE_UPSCALERS "" CACHE PATH "the SDK prefix's upscalers directory (tools/native_sdk_fetch.py)")
set(_dlss "${CORE_UPSCALERS}/dlss")
set(_fsr "${CORE_UPSCALERS}/fsr/Kits/FidelityFX")
set(_upscaler_runtime "${CMAKE_BINARY_DIR}/upscaler_runtime")
file(REMOVE_RECURSE "${_upscaler_runtime}")
# DLSS through the NGX bridge (ngx_bridge/ngx_bridge.h): its own shared library linking NGX's static-runtime library
# with the static runtime, so neither it nor the core imports msvcp140 (shiboken6's older copy is the process's);
# the core loads it at runtime from its own folder and calls its C functions.
if(CORE_UPSCALERS AND EXISTS "${_dlss}/include/nvsdk_ngx_vk.h")
    if(WIN32 AND EXISTS "${_dlss}/lib/Windows_x86_64/x64/nvsdk_ngx_s.lib")
        add_library(srpss_ngx SHARED ngx_bridge/ngx_bridge.cpp)
        set_property(TARGET srpss_ngx PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreaded")
        target_link_libraries(srpss_ngx PRIVATE "${_dlss}/lib/Windows_x86_64/x64/nvsdk_ngx_s.lib")
        set(_ngx_runtime "${_dlss}/lib/Windows_x86_64/rel/nvngx_dlss.dll")
        set(_has_dlss ON)
    elseif(CMAKE_SYSTEM_NAME STREQUAL "Linux" AND EXISTS "${_dlss}/lib/Linux_x86_64/libnvsdk_ngx.a")
        add_library(srpss_ngx SHARED ngx_bridge/ngx_bridge.cpp)
        target_link_libraries(srpss_ngx PRIVATE "${_dlss}/lib/Linux_x86_64/libnvsdk_ngx.a" ${CMAKE_DL_LIBS})
        set(_ngx_runtime "${_dlss}/lib/Linux_x86_64/rel/libnvidia-ngx-dlss.so.310.9.16")
        set(_has_dlss ON)
    endif()
    if(_has_dlss)
        target_include_directories(srpss_ngx PRIVATE "${_dlss}/include" "${CORE_VULKAN_INCLUDE}")
        set_target_properties(srpss_ngx PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${_upscaler_runtime}"
                              LIBRARY_OUTPUT_DIRECTORY "${_upscaler_runtime}")
        add_dependencies(_srpss_native_core srpss_ngx)
        target_compile_definitions(_srpss_native_core PRIVATE SRPSS_HAS_DLSS=1)
        file(COPY "${_ngx_runtime}" DESTINATION "${_upscaler_runtime}")
        file(COPY "${_dlss}/LICENSE.txt" DESTINATION "${_upscaler_runtime}/licences/dlss")
        message(STATUS "Upscalers: NVIDIA DLSS (the NGX bridge) from ${_dlss}")
    endif()
endif()
if(WIN32 AND CORE_UPSCALERS AND EXISTS "${_fsr}/api/include/vk/ffx_api_vk.h"
   AND EXISTS "${_fsr}/signedbin/amd_fidelityfx_loader_vk.dll")
    target_include_directories(_srpss_native_core PRIVATE "${_fsr}/api/include" "${_fsr}/upscalers/include")
    target_compile_definitions(_srpss_native_core PRIVATE SRPSS_HAS_FSR=1)
    file(COPY "${_fsr}/signedbin/amd_fidelityfx_loader_vk.dll" "${_fsr}/signedbin/amd_fidelityfx_upscaler_vk.dll"
         DESTINATION "${_upscaler_runtime}")
    file(COPY "${CORE_UPSCALERS}/fsr/docs/license.md" DESTINATION "${_upscaler_runtime}/licences/fsr")
    message(STATUS "Upscalers: AMD FSR from ${_fsr}")
elseif(CMAKE_SYSTEM_NAME STREQUAL "Linux" AND CORE_UPSCALERS AND EXISTS "${_fsr}/backend/vk/ffx_vk.cpp"
       AND EXISTS "${CORE_UPSCALERS}/fsr/permutations/ffx_fsr3upscaler_accumulate_pass_permutations.h")
    # Linux: the same FFX API, built from AMD's v2.4.0 source with the shader permutations
    # tools/ffx_shader_permutations.py made (ffx_loader/CMakeLists.txt): libamd_fidelityfx_loader_vk.so holds the
    # loader and the FSR 3.1 upscaler that Windows ships as two signed DLLs.
    set(FFX_ROOT "${_fsr}")
    set(FFX_PERMUTATIONS "${CORE_UPSCALERS}/fsr/permutations")
    set(FFX_VULKAN_INCLUDE "${CORE_VULKAN_INCLUDE}")
    set(FFX_OUTPUT_DIR "${_upscaler_runtime}")
    add_subdirectory(ffx_loader)
    add_dependencies(_srpss_native_core amd_fidelityfx_loader_vk)
    target_include_directories(_srpss_native_core PRIVATE "${_fsr}/api/include" "${_fsr}/upscalers/include")
    target_compile_definitions(_srpss_native_core PRIVATE SRPSS_HAS_FSR=1)
    file(COPY "${CORE_UPSCALERS}/fsr/docs/license.md" DESTINATION "${_upscaler_runtime}/licences/fsr")
    message(STATUS "Upscalers: AMD FSR built from ${_fsr}")
endif()
if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
    target_compile_definitions(_srpss_native_core PRIVATE _GNU_SOURCE)
    target_link_libraries(_srpss_native_core PRIVATE ${CMAKE_DL_LIBS})
endif()
if(MSVC)
    target_compile_options(_srpss_native_core PRIVATE /W4 /permissive- /Zc:__cplusplus /utf-8)
    # No FH4 exception handler (compile /d2FH4-, link /d2:-FH4-): the module then imports nothing from
    # vcruntime140_1.dll, whose in-process copy is shiboken6's, older than the runner's compiler (build round 1 of
    # N2.1: 14.44 against cl 19.51). It needs only vcruntime140.dll, Python's own copy, at least as new as the compiler.
    # rendering/native/runtime_check.py refuses the module otherwise.
    target_compile_options(_srpss_native_core PRIVATE /d2FH4-)
    target_link_options(_srpss_native_core PRIVATE /d2:-FH4-)
endif()
