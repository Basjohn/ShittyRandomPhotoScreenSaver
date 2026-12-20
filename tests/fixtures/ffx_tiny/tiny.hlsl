// A tiny compute shader for tests/test_ffx_shader_permutations.py: one resource of each kind the FFX Vulkan backend
// binds, at FSR's register shifts (t 0, u 128, b 256, s 320), and one switch (TINY_OPTION) that changes the code.
// Compiled by DXC v1.10.2611: dxc -spirv -fspv-target-env=vulkan1.1 -E CS -T cs_6_2 -O3 -fvk-t-shift 0 0
// -fvk-u-shift 128 0 -fvk-b-shift 256 0 -fvk-s-shift 320 0 -DTINY_OPTION=<0|1> -Fo tiny_<0|1>.spv tiny.hlsl
cbuffer cbTiny : register(b0) { float4 scale; };
Texture2D<float4> r_color : register(t1);
Texture2D<float> r_layers[3] : register(t2);
StructuredBuffer<float> r_weights : register(t5);
RWTexture2D<float4> rw_output : register(u0);
RWStructuredBuffer<uint> rw_counter : register(u1);
SamplerState s_LinearClamp : register(s1);

[numthreads(8, 8, 1)]
void CS(uint2 id : SV_DispatchThreadID)
{
    float4 value = r_color.SampleLevel(s_LinearClamp, float2(id) / 64.0, 0) * scale;
    value.x += r_layers[0][id] + r_layers[2][id] + r_weights[id.x];
#if TINY_OPTION
    value *= 2.0;
#endif
    rw_output[id] = value;
    InterlockedAdd(rw_counter[0], 1);
}
