// The one miniz call AMD's Vulkan backend makes (api/internal/ffx_blob_decompress.h: mz_uncompress on a blob that
// starts with the FFXZ magic), for SRPSS's Linux FFX library. The published v2.4.0 source does not include miniz, and
// this library embeds no compressed blob (tools/ffx_shader_permutations.py writes raw SPIR-V), so a compressed blob is
// refused: ffxDecompressShaderBlob then passes the bytes through and vkCreateShaderModule fails loudly.
#pragma once

typedef unsigned char mz_uint8;
typedef unsigned long mz_ulong;

#define MZ_OK 0
#define MZ_DATA_ERROR (-3)

static inline int mz_uncompress(unsigned char *, mz_ulong *, const unsigned char *, mz_ulong)
{
    return MZ_DATA_ERROR;
}
