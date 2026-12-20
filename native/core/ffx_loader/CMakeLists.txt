# libamd_fidelityfx_loader_vk.so: AMD's FFX API with the FSR 3.1 upscaler and its Vulkan backend, built on Linux from
# the pinned FidelityFX SDK v2.4.0 source (tools/native_sdk_fetch.py) and the shader permutation headers
# tools/ffx_shader_permutations.py generates (Upscalers_DLSS_FSR.md, "Linux: FSR built from AMD's source"). Windows loads AMD's signed
# amd_fidelityfx_loader_vk.dll instead. Added by ../CMakeLists.txt with FFX_ROOT (the SDK's Kits/FidelityFX),
# FFX_PERMUTATIONS, FFX_VULKAN_INCLUDE and FFX_OUTPUT_DIR; the core loads it with dlopen from its own folder
# (src/upscalers.cpp), so its name is the core's contract: libamd_fidelityfx_loader_vk.so.
# AMD's sources stay byte-identical; srpss_ffx_compat.h (force-included) supplies what GCC lacks and what the published
# source omits (the driver-side provider), srpss_ffx_providers.cpp the provider list, miniz.h the one call into miniz.
# scripts/linux/ffx_loader_smoke.sh reads _ffx_sources below (one list).
set(_ffx_sources
    api/internal/ffx_api.cpp
    api/internal/ffx_assert.cpp
    api/internal/ffx_message.cpp
    api/internal/ffx_object_management.cpp
    api/internal/ffx_query_fallback.cpp
    backend/vk/ffx_vk.cpp
    backend/vk/ffx_backends_vk.cpp
    upscalers/fsr3/internal/ffx_fsr3upscaler.cpp
    upscalers/fsr3/internal/ffx_fsr3upscaler_shaderblobs.cpp
    upscalers/fsr3/internal/ffx_provider_fsr3upscale.cpp
)
list(TRANSFORM _ffx_sources PREPEND "${FFX_ROOT}/")
add_library(amd_fidelityfx_loader_vk SHARED ${_ffx_sources} "${CMAKE_CURRENT_SOURCE_DIR}/srpss_ffx_providers.cpp")
set_target_properties(amd_fidelityfx_loader_vk PROPERTIES
    OUTPUT_NAME amd_fidelityfx_loader_vk
    CXX_STANDARD 20 CXX_STANDARD_REQUIRED ON
    CXX_VISIBILITY_PRESET hidden VISIBILITY_INLINES_HIDDEN ON
    LIBRARY_OUTPUT_DIRECTORY "${FFX_OUTPUT_DIR}")
target_include_directories(amd_fidelityfx_loader_vk PRIVATE
    "${CMAKE_CURRENT_SOURCE_DIR}" "${FFX_ROOT}" "${FFX_ROOT}/api/include" "${FFX_ROOT}/upscalers/include"
    "${FFX_PERMUTATIONS}" "${FFX_VULKAN_INCLUDE}")
target_compile_definitions(amd_fidelityfx_loader_vk PRIVATE FFX_UPSCALER=1)
target_compile_options(amd_fidelityfx_loader_vk PRIVATE -include "${CMAKE_CURRENT_SOURCE_DIR}/srpss_ffx_compat.h")
set_source_files_properties(${_ffx_sources} PROPERTIES COMPILE_OPTIONS -w)   # AMD's code, compiled as published
# The backend calls a few Vulkan loader exports directly (vkGetPhysicalDeviceProperties2, ...): the loader every
# Vulkan system has (the core dlopens the same libvulkan.so.1). libstdc++ links statically, so the library carries no
# C++ runtime of its own beside the process's; its only exports are the five FFX entry points.
find_library(FFX_VULKAN_LOADER NAMES vulkan libvulkan.so.1 REQUIRED)
target_link_libraries(amd_fidelityfx_loader_vk PRIVATE "${FFX_VULKAN_LOADER}")
target_link_options(amd_fidelityfx_loader_vk PRIVATE -static-libstdc++ -static-libgcc -Wl,--exclude-libs,ALL
                    -Wl,--no-undefined)
